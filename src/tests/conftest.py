from __future__ import annotations

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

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
