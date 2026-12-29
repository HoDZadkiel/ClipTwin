"""圖片解碼：一次讀完檔案內容，產生灰階畫面、縮圖與基本資料。只從記憶體解碼，不碰原檔。"""

from __future__ import annotations

import io
import warnings
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from cliptwin.hashing import SIDE

IMAGE_EXTS = frozenset({"jpg", "jpeg", "jpe", "jfif", "png", "webp", "bmp", "tif", "tiff", "gif"})
HEIC_EXTS = frozenset({"heic", "heif"})
VIDEO_EXTS = frozenset({"mp4", "m4v", "mkv", "mov", "avi", "wmv", "flv", "webm", "ts", "m2ts", "mts",
                        "mpg", "mpeg", "3gp", "rmvb", "vob"})

MAX_PIXELS = 400_000_000  # 超過就視為異常檔案，避免解碼時吃光記憶體
THUMB_SHORT = 256
THUMB_LONG = 1024

Image.MAX_IMAGE_PIXELS = None  # 改用 MAX_PIXELS 自己檢查，訊息比較清楚

try:  # 選用：pip install "cliptwin[heic]"
    import pillow_heif

    pillow_heif.register_heif_opener()
    HEIC_OK = True
except ImportError:
    HEIC_OK = False

# 只解這些格式，看的是內容不是副檔名。其他格式不能放進來：EPS 會執行外部的 Ghostscript，
# WMF 交給系統解析，ICO／ICNS 內嵌的圖會繞過 MAX_PIXELS
FORMATS = ("JPEG", "PNG", "WEBP", "BMP", "TIFF", "GIF", *(("HEIF",) if HEIC_OK else ()))


class DecodeError(Exception):
    """檔案內容無法解碼（壞檔、不支援的格式、尺寸異常）。"""


@dataclass(frozen=True, slots=True)
class DecodedImage:
    width: int   # 依 EXIF 方向轉正後的尺寸
    height: int
    format: str
    gray: np.ndarray  # (256, 256) uint8
    thumb: bytes      # JPEG，短邊最多 256


def _to_rgb(im: Image.Image) -> Image.Image:
    if im.mode.startswith("I;16") or im.mode in ("I", "F"):
        a = np.asarray(im, dtype=np.float32)
        top = 65535.0 if im.mode != "F" else float(a.max()) or 1.0
        if im.mode == "F" and top <= 1.0:
            top = 1.0
        return Image.fromarray(np.clip(a / top * 255, 0, 255).astype(np.uint8)).convert("RGB")
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        rgba = im.convert("RGBA")  # 透明處以白色填滿，和一般去背圖轉 JPG 的結果一致
        return Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")
    return im.convert("RGB")


def decode_image(data: bytes) -> DecodedImage:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with Image.open(io.BytesIO(data), formats=FORMATS) as im:
                fmt = im.format or "?"
                w, h = im.size
                if w * h > MAX_PIXELS:
                    raise DecodeError(f"尺寸 {w}×{h} 超過上限")
                if w < 2 or h < 2:
                    raise DecodeError(f"尺寸 {w}×{h} 太小")
                if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):  # 轉 90 度的方向
                    w, h = h, w
                im.draft("RGB", (THUMB_SHORT * 2, THUMB_SHORT * 2))  # JPEG 先用較小尺寸解碼，快很多
                im.load()
                rgb = _to_rgb(ImageOps.exif_transpose(im))
    except DecodeError:
        raise
    except UnidentifiedImageError:
        raise DecodeError("不是圖片，或檔案已損壞") from None
    except Exception as exc:  # noqa: BLE001 — Pillow 對壞檔會丟出各種例外
        raise DecodeError(f"{type(exc).__name__}: {exc}") from exc

    # BILINEAR 在 Pillow 縮小時會平均涵蓋的範圍；BOX 遇到非整數倍率會偏移零點幾個像素，複核時會誤認成位移
    gray = np.asarray(rgb.convert("L").resize((SIDE, SIDE), Image.Resampling.BILINEAR), dtype=np.uint8)
    scale = min(1.0, THUMB_SHORT / min(rgb.size), THUMB_LONG / max(rgb.size))
    tw, th = max(1, round(rgb.width * scale)), max(1, round(rgb.height * scale))
    thumb = rgb.resize((tw, th), Image.Resampling.BILINEAR) if scale < 1 else rgb
    buf = io.BytesIO()
    thumb.save(buf, "JPEG", quality=92, subsampling=0)
    return DecodedImage(w, h, fmt, gray, buf.getvalue())


def thumb_gray(jpeg: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(jpeg), formats=("JPEG",)) as im:
        return np.asarray(im.convert("L"), dtype=np.uint8)


def preview(data: bytes, longest: int = 2000) -> bytes:
    """轉成瀏覽器看得懂的 JPEG，給對照畫面用。"""
    try:
        with Image.open(io.BytesIO(data), formats=FORMATS) as im:
            if im.width * im.height > MAX_PIXELS:
                raise DecodeError("尺寸超過上限")
            rgb = _to_rgb(ImageOps.exif_transpose(im))
    except DecodeError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DecodeError(f"{type(exc).__name__}: {exc}") from exc
    rgb.thumbnail((longest, longest))
    buf = io.BytesIO()
    rgb.save(buf, "JPEG", quality=90)
    return buf.getvalue()
