from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import EpsImagePlugin, Image, ImageDraw, ImageFilter, ImageFont

from cliptwin.decode import DecodeError, decode_image, preview, thumb_gray
from cliptwin.hashing import FRAME, frame_features, hamming
from cliptwin.verify import NEAR, REVIEW, SAME, Limits, judge, pixel_diff
from tests.conftest import picture, screen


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


def nearly_blank() -> Image.Image:
    """幾乎空白的頁面：中間只有幾排淡淡的方塊。"""
    im = Image.new("RGB", (1200, 1700), "white")
    d = ImageDraw.Draw(im)
    for y in range(8):
        for x in range(12):
            if (x * 7 + y * 5) % 4:
                d.rectangle((420 + x * 30, 760 + y * 30, 440 + x * 30, 780 + y * 30), fill=(200, 200, 200))
    return im


def test_nearly_blank_page_ignores_compression_noise():
    """空白處的差異接近 0，壓縮雜訊的倍數會被放大；實際只差幾個灰階時仍是同一張。"""
    im = nearly_blank()
    small = im.resize((256, 363), Image.Resampling.LANCZOS)
    p = pixel_diff(feats(encode(im))[1], feats(encode(small, quality=60))[1])
    assert judge(p, Limits(noise_gray=0)) != SAME  # 沒有這條規則就會漏掉
    assert judge(p) == SAME


def test_nearly_blank_page_with_added_mark_is_not_same():
    im = nearly_blank()
    marked = im.copy()
    ImageDraw.Draw(marked).rectangle((900, 1500, 960, 1560), fill="black")  # 約短邊 5%，例如多了頁碼或標誌
    assert judge(pixel_diff(feats(encode(im))[1], feats(encode(marked))[1])) != SAME


@pytest.mark.parametrize("other", ["26 July 2024", "13 July 2024"])
def test_screens_differing_only_in_text_are_not_same(other):
    """只差日期的截圖是不同紀錄；判為重複的話，使用者可能刪掉其中一張。"""
    a, b = (feats(encode(screen(d)))[1] for d in ("12 July 2024", other))
    p = pixel_diff(a, b)
    assert judge(p, Limits(same_fine=float("inf"))) == SAME  # 沒有這條規則就會誤判
    assert judge(p) != SAME


@pytest.mark.parametrize("width", [720, 512, 256])
def test_smaller_copy_of_a_screen_is_same(width):
    """同一張截圖縮小、重新壓縮後，文字會變模糊，仍是同一張。"""
    im = screen("12 July 2024")
    small = im.resize((width, round(width * 1920 / 1080)), Image.Resampling.LANCZOS)
    assert judge(pixel_diff(feats(encode(im))[1], feats(encode(small, quality=60))[1])) == SAME


def test_slightly_blurred_copy_of_a_screen_is_same():
    """整張變模糊不是內容不同；只差日期時，模糊也不能掩蓋差異。"""
    im = screen("12 July 2024")
    soft, other = (feats(encode(i.filter(ImageFilter.GaussianBlur(3))))[1] for i in (im, screen("26 July 2024")))
    assert judge(pixel_diff(feats(encode(im))[1], soft)) == SAME
    assert judge(pixel_diff(feats(encode(im))[1], other)) != SAME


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


@pytest.mark.parametrize("fmt", ["JPEG", "MPO", "PNG", "WEBP", "BMP", "TIFF", "GIF"])
def test_supported_formats_decode(fmt):
    kw = {"save_all": True, "append_images": [picture(7)]} if fmt == "MPO" else {}  # 手機照片常是 MPO
    d = decode_image(encode(picture(6), fmt, **kw))
    assert (d.width, d.height, d.format) == (800, 600, fmt)


@pytest.mark.parametrize("read", [decode_image, preview])
def test_eps_never_reaches_ghostscript(read, monkeypatch):
    """Pillow 解 EPS 時會執行外部的 Ghostscript，在 Windows 還會先找目前資料夾；副檔名可以偽裝，所以要看內容。"""
    called = []
    monkeypatch.setattr(EpsImagePlugin, "Ghostscript", lambda *a, **k: called.append(a))
    with pytest.raises(DecodeError, match="不是圖片|UnidentifiedImageError"):
        read(encode(picture(8), "EPS"))
    assert not called


@pytest.mark.parametrize("read", [decode_image, preview])
@pytest.mark.parametrize("fmt", ["ICO", "ICNS"])
def test_icon_containers_are_rejected(read, fmt):
    """圖示檔裡可以藏比標示尺寸大很多的圖，像素上限擋不到。"""
    with pytest.raises(DecodeError, match="不是圖片|UnidentifiedImageError"):
        read(encode(picture(9, (256, 256)), fmt))


def test_wmf_is_rejected():
    header = b"\xd7\xcd\xc6\x9a" + bytes([0, 0, 0, 0, 0, 0, 100, 0, 100, 0, 96, 0]) + bytes(6) + b"\x01\x00\t\x00" + bytes(40)
    with pytest.raises(DecodeError, match="不是圖片"):
        decode_image(header)
