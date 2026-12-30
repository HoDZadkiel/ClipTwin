from __future__ import annotations

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from cliptwin.db import connect


def picture(seed: int, size: tuple[int, int] = (800, 600)) -> Image.Image:
    """每個 seed 一張構圖不同、有細節的圖。"""
    r = np.random.default_rng(seed)
    w, h = size
    low = Image.fromarray(r.integers(0, 256, (6, 8, 3), dtype=np.uint8)).resize(size, Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(low)
    for _ in range(12):
        x, y, s = r.uniform(0, w), r.uniform(0, h), r.uniform(20, 120)
        d.ellipse((x - s, y - s / 2, x + s, y + s / 2), fill=tuple(int(c) for c in r.integers(0, 256, 3)))
    noise = Image.fromarray(r.integers(0, 256, (h, w), dtype=np.uint8)).filter(ImageFilter.GaussianBlur(1.5))
    return Image.blend(low, Image.merge("RGB", [noise] * 3), 0.15)


def screen(date: str, clock: str = "10:37") -> Image.Image:
    """手機程式的查詢頁：版面固定，只有日期會變。"""
    im = Image.new("RGB", (1080, 1920), (90, 190, 235))
    d = ImageDraw.Draw(im)
    big, mid = ImageFont.load_default(56), ImageFont.load_default(44)
    d.rectangle((0, 0, 1080, 220), fill=(30, 140, 190))
    d.text((30, 20), clock, font=mid, fill="white")
    d.text((40, 120), "Flights", font=big, fill="white")
    for y, label in ((280, "From"), (460, "To"), (640, "Depart"), (820, "Class")):
        d.rounded_rectangle((30, y, 1050, y + 150), 20, fill="white")
        d.text((70, y + 45), label, font=mid, fill=(60, 60, 60))
    d.text((640, 685), date, font=mid, fill=(20, 20, 20))
    d.text((760, 865), "Economy", font=mid, fill=(20, 20, 20))
    d.rounded_rectangle((30, 1650, 1050, 1800), 20, fill=(255, 170, 60))
    d.text((490, 1695), "Find", font=mid, fill="white")
    return im


@pytest.fixture
def pics(tmp_path):
    d = tmp_path / "照片"
    d.mkdir()
    return d


@pytest.fixture
def home(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def con(home):
    c = connect(home)
    yield c
    c.close()


def names(con, status="same") -> list[list[str]]:
    from cliptwin import report

    return sorted(sorted(m["rel_path"] for m in g["members"]) for g in report.groups(con, status))
