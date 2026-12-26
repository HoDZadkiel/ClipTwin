from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from cliptwin.decode import DecodeError, decode_image, thumb_gray
from cliptwin.hashing import FRAME, frame_features, hamming
from cliptwin.verify import NEAR, REVIEW, SAME, judge, pixel_diff
from tests.conftest import picture


def encode(im, fmt="JPEG", **kw) -> bytes:
    buf = io.BytesIO()
    im.save(buf, fmt, **kw)
    return buf.getvalue()


def feats(data: bytes):
    d = decode_image(data)
    return frame_features(d.gray[None])[0], thumb_gray(d.thumb)


def test_frame_format_is_fixed():
    assert FRAME.itemsize == 167  # 已存的資料靠這個格式解讀，改了要升 FEATURE_VERSION


def test_blocks_localize_a_corner_change():
    """第三階段的基礎：只改右下角時，其他分區的雜湊不變。"""
    a = np.asarray(picture(1).convert("L").resize((256, 256)))
    b = a.copy()
    b[200:256, 200:256] = np.random.default_rng(0).integers(0, 256, (56, 56))
    fa, fb = frame_features(np.stack([a, b]))
    d = np.bitwise_count(fa["blocks"] ^ fb["blocks"])
    assert d[15] > 16 and (d[:15] == 0).all()


def test_flat_image_is_low_quality_and_masked():
    f = frame_features(np.full((1, 256, 256), 120, np.uint8))[0]
    assert f["quality"] == 0 and f["mask"] == 0


@pytest.mark.parametrize("scale", [0.3, 0.45, 0.77])
@pytest.mark.parametrize("quality", [90, 50])
def test_resized_copy_is_same(scale, quality):
    im = picture(2, (1600, 1200))
    small = im.resize((round(1600 * scale), round(1200 * scale)), Image.Resampling.LANCZOS)
    (fa, ta), (fb, tb) = feats(encode(im, "PNG")), feats(encode(small, quality=quality))
    assert hamming(fa["whole"], fb["whole"]) <= 20
    assert judge(pixel_diff(ta, tb)) == SAME


def test_shifted_shot_is_not_same():
    im = picture(3, (1300, 1000))
    a, b = im.crop((20, 20, 1220, 920)), im.crop((30, 26, 1230, 926))  # 移動約 1.3%
    assert judge(pixel_diff(feats(encode(a))[1], feats(encode(b))[1])) == NEAR


def test_tiny_copy_needs_review():
    im = picture(4)
    small = im.resize((106, 80), Image.Resampling.LANCZOS)
    assert judge(pixel_diff(feats(encode(im))[1], feats(encode(small))[1])) == REVIEW


def test_exif_rotation_is_applied():
    im = picture(5)
    exif = Image.Exif()
    exif[0x0112] = 6
    rotated = encode(im.rotate(90, expand=True), exif=exif.tobytes())  # 觀看時會轉回原方向
    d = decode_image(rotated)
    assert (d.width, d.height) == (800, 600)
    assert hamming(feats(encode(im))[0]["whole"], feats(rotated)[0]["whole"]) <= 12


@pytest.mark.parametrize("mode", ["L", "P", "RGBA", "LA", "CMYK", "1", "I;16"])
def test_color_modes(mode):
    im = picture(6)
    if mode == "I;16":
        im = Image.fromarray(np.asarray(im.convert("L")).astype(np.uint16) * 257)
    else:
        im = im.convert(mode)
    d = decode_image(encode(im, "TIFF"))
    assert d.gray.shape == (256, 256) and d.gray.std() > 10


@pytest.mark.parametrize("data", [b"", b"not an image", encode(picture(7))[:400]])
def test_broken_files_raise_decode_error(data):
    with pytest.raises(DecodeError):
        decode_image(data)
