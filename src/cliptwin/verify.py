"""像素複核：雜湊相近的兩張圖，用縮圖分辨「同一張」與「只是很像」（連拍、局部修改、同版面文件）。

只看像素差不夠：同一張圖縮小又重壓縮後的雜訊，可以比連拍的差異還大。因此量兩件事：
- 位移（flow）：每一區各自估計要移動多少才對得上。同一張圖不論怎麼縮放、壓縮都接近 0，
  連拍則因為手的移動而明顯大於 0。
- 局部差異（worst／peak）：有沒有某一區的差異遠大於其他區，抓得到被改掉或走動的東西。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

# 判斷規則或門檻改了就加一：只重跑比對，不重讀圖片
VERIFY_VERSION = 2

CELLS = 6
WORK_SIDE = 128
MIN_CERTAIN_SIDE = 128  # 短邊小於此值時細節不足，只給「待確認」

SAME = "same"        # 同一張圖
REVIEW = "review"    # 可能是同一張，要人看
NEAR = "near"        # 很像但不是同一張（連拍、局部不同）


@dataclass(frozen=True, slots=True)
class Limits:
    """門檻以縮放、壓縮與模擬連拍的資料校正（docs/evaluation.md）。flow 的單位是短邊的千分之一。"""

    same_flow: float = 1.5
    same_flow90: float = 3.0
    same_worst: float = 0.25
    same_peak: float = 4.0
    noise_gray: float = 3.0  # 差異最大的一區也不到這麼多灰階，就只是壓縮雜訊，不看 peak
    near_flow: float = 3.0
    near_worst: float = 0.60
    near_peak: float = 7.0


@dataclass(frozen=True, slots=True)
class PixelDiff:
    side: int       # 比對時的短邊
    flow: float     # 各區位移的中位數
    flow90: float   # 位移較大的那些區
    overall: float  # 整張的差異，相對於畫面對比
    worst: float    # 差異最大的一區
    peak: float     # 最大的一區是一般區的幾倍
    gray: float     # 差異最大的一區差幾個灰階（0～255）


def _prepare(gray: np.ndarray, w: int, h: int) -> np.ndarray:
    im = Image.fromarray(gray)
    if im.size != (w, h):
        im = im.resize((w, h), Image.Resampling.BILINEAR)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.0)), np.float32)  # 先抹掉壓縮雜訊
    return a - a.mean()


def pixel_diff(a: np.ndarray, b: np.ndarray) -> PixelDiff:
    """a、b：灰階縮圖（uint8，保留原比例）。"""
    side = min(WORK_SIDE, *a.shape, *b.shape)
    ref = a if min(a.shape) >= min(b.shape) else b
    k = side / min(ref.shape)
    h, w = max(8, round(ref.shape[0] * k)), max(8, round(ref.shape[1] * k))
    x, y = _prepare(a, w, h), _prepare(b, w, h)
    contrast = max(float((y * y).mean()), 1e-6)
    x = x * (float((x * y).mean()) / max(float((x * x).mean()), 1e-6))  # 對比不同時先拉齊
    gy, gx = np.gradient((x + y) / 2)
    d = y - x

    ys = np.linspace(1, h - 1, CELLS + 1).astype(int)
    xs = np.linspace(1, w - 1, CELLS + 1).astype(int)
    flow, residual, texture = [], [], []
    for y0, y1 in zip(ys, ys[1:]):
        for x0, x1 in zip(xs, xs[1:]):
            grad = np.stack([gx[y0:y1, x0:x1].ravel(), gy[y0:y1, x0:x1].ravel()], 1)
            diff = d[y0:y1, x0:x1].ravel()
            n = max(len(diff), 1)
            normal = grad.T @ grad
            texture.append(float(np.trace(normal)) / n)
            # 加一點正則化，平坦的區不會算出誇張的位移
            shift = np.linalg.solve(normal + np.eye(2) * n * max(0.05 * contrast / side, 1e-6), -grad.T @ diff)
            flow.append(float(np.hypot(*shift)) / side * 1000)
            residual.append(float((diff * diff).sum()) / n)
    f, r, t = np.array(flow), np.array(residual), np.array(texture)
    used = f[t > 0.02 * t.max()] if t.max() > 0 else f
    return PixelDiff(
        side=side,
        flow=float(np.median(used)),
        flow90=float(np.percentile(used, 90)),
        overall=float(np.sqrt((d * d).mean() / contrast)),
        worst=float(np.sqrt(r.max() / contrast)),
        peak=float(np.sqrt(r.max() / (np.median(r) + 4e-4 * contrast))),
        gray=float(np.sqrt(r.max())),
    )


def judge(p: PixelDiff, lim: Limits = Limits()) -> str:
    small = p.side < MIN_CERTAIN_SIDE
    slack = MIN_CERTAIN_SIDE / max(p.side, 1)  # 圖越小，一個像素的誤差占比越大
    noise = p.gray <= lim.noise_gray  # 幾乎空白的頁面，一般區的差異接近 0，倍數會被放大
    if (p.flow > lim.near_flow * slack or p.worst > lim.near_worst * slack
            or (p.peak > lim.near_peak and p.worst > lim.same_worst / 2 and not noise)):
        return NEAR
    if small:
        return REVIEW
    if (p.flow <= lim.same_flow and p.flow90 <= lim.same_flow90 and p.worst <= lim.same_worst
            and (p.peak <= lim.same_peak or p.worst <= lim.same_worst / 3 or noise)):
        return SAME
    return REVIEW
