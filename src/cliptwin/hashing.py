"""畫面特徵：全畫面雜湊（256 位元）、4×4 分區雜湊（每區 64 位元）、有效區遮罩、畫質分數。

圖片是「只有一張畫面的影片」：圖片與影片用同一種紀錄格式（FRAME），
第二～四階段直接沿用，不必重算第一階段的資料。

輸入一律是 256×256 灰階（長寬各自縮放，不保留比例）；長寬比另外比對。
"""

from __future__ import annotations

import numpy as np

# 改了輸入尺寸、雜湊算法或 FRAME 格式就要加一：既有特徵會在下次掃描時重算
FEATURE_VERSION = 1

SIDE = 256
GRID = 4
FLAT_STD = 4.0  # 分區的標準差低於此值視為純色，不參與分區比對

FRAME = np.dtype([
    ("t_ms", "<u4"),        # 影片中的時間；圖片固定為 0
    ("whole", "<u8", (4,)),
    ("blocks", "<u8", (GRID * GRID,)),
    ("mask", "<u2"),        # 第 k 位元為 1 表示第 k 區有足夠紋理
    ("quality", "u1"),      # 0～100，太低代表畫面幾乎沒有內容
])


def _dct_rows(n: int, count: int) -> np.ndarray:
    """n 點 DCT-II 的第 1～count 列（略過直流，亮度整體偏移不影響雜湊）。"""
    k = np.arange(1, count + 1)[:, None]
    x = np.arange(n)[None, :]
    return (np.sqrt(2.0 / n) * np.cos(np.pi * (2 * x + 1) * k / (2 * n))).astype(np.float32)


_DCT_WHOLE = _dct_rows(64, 16)
_DCT_BLOCK = _dct_rows(32, 8)


def _median_bits(coef: np.ndarray) -> np.ndarray:
    flat = coef.reshape(len(coef), -1)
    bits = flat > np.median(flat, axis=1, keepdims=True)
    return np.packbits(bits, axis=1).view("<u8")


def _quality(small: np.ndarray) -> np.ndarray:
    """相鄰像素差的總量，換算成 0～100（與 PDQ 的畫質分數同樣的概念）。"""
    dx = np.trunc(np.abs(np.diff(small, axis=2)) * 100 / 255).sum((1, 2))
    dy = np.trunc(np.abs(np.diff(small, axis=1)) * 100 / 255).sum((1, 2))
    return np.minimum(100, (dx + dy) // 90).astype(np.uint8)


def frame_features(gray: np.ndarray, t_ms: np.ndarray | None = None) -> np.ndarray:
    """gray：(n, 256, 256) uint8；回傳 n 筆 FRAME。"""
    if gray.ndim != 3 or gray.shape[1:] != (SIDE, SIDE):
        raise ValueError(f"需要 (n, {SIDE}, {SIDE}) 的灰階畫面，收到 {gray.shape}")
    n = len(gray)
    f = gray.astype(np.float32)
    out = np.zeros(n, FRAME)
    if t_ms is not None:
        out["t_ms"] = t_ms

    small = f.reshape(n, 64, 4, 64, 4).mean((2, 4))
    out["whole"] = _median_bits(_DCT_WHOLE @ small @ _DCT_WHOLE.T)
    out["quality"] = _quality(small)

    b = SIDE // GRID
    blocks = f.reshape(n, GRID, b, GRID, b).transpose(0, 1, 3, 2, 4).reshape(-1, b, b)
    textured = blocks.std((1, 2)).reshape(n, -1) > FLAT_STD
    half = blocks.reshape(-1, b // 2, 2, b // 2, 2).mean((2, 4))
    out["blocks"] = _median_bits(_DCT_BLOCK @ half @ _DCT_BLOCK.T).reshape(n, -1)
    out["mask"] = (textured * (1 << np.arange(GRID * GRID))).sum(1).astype(np.uint16)
    return out


def hamming(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """最後一軸為 uint64 字組的漢明距離，支援 broadcast。"""
    return np.bitwise_count(a ^ b).sum(-1, dtype=np.int32)
