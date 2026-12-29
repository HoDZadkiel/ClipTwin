"""測試資料：用使用者自己的原圖產生各種版本，量找回率與誤配率（驗收第一階段用）。

產生的內容：
- 每張原圖縮成短邊 1080／512／256／128（不放大），各以 JPEG 品質 90 與 60 存檔 → 應該全部找回
- 每張原圖的模擬連拍：手的輕微移動、旋轉、曝光差、雜訊，以及畫面中有東西走動 → 不該當成同一張
- 使用者提供的真實連拍（選用）→ 不該當成同一張
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from cliptwin.db import connect
from cliptwin.decode import FORMATS, IMAGE_EXTS, _to_rgb
from cliptwin.match import MatchOptions, match_images
from cliptwin.scan import scan

SIDES = (1080, 512, 256, 128)
QUALITIES = (90, 60)
MANIFEST = "manifest.json"

# 驗收標準（規劃文件的第一階段）
MIN_RECALL = 0.99
MAX_FALSE = 0.001


class TestsetError(Exception):
    __test__ = False  # pytest 不要把它當成測試類別


def _images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix[1:].lower() in IMAGE_EXTS)


def _open(path: Path) -> Image.Image:
    with Image.open(path, formats=FORMATS) as im:
        return _to_rgb(ImageOps.exif_transpose(im))


def _burst(im: Image.Image, seed: int, kind: str) -> tuple[Image.Image, Image.Image]:
    """同一個場景的前後兩張。裁掉邊緣，避免旋轉或移動後出現空白。"""
    r = np.random.default_rng(seed)
    w, h = im.size
    short = min(w, h)
    dx = dy = angle = 0.0
    if kind == "移動":  # 短邊的 0.6%～3%
        a = r.uniform(0, 2 * np.pi)
        d = r.uniform(0.006, 0.03) * short
        dx, dy = d * np.cos(a), d * np.sin(a)
        angle = r.uniform(-0.8, 0.8)
    second = im.rotate(angle, Image.Resampling.BICUBIC).transform(
        im.size, Image.Transform.AFFINE, (1, 0, dx, 0, 1, dy), Image.Resampling.BICUBIC)
    m = int(0.05 * short) + 1
    box = (m, m, w - m, h - m)
    first, second = im.crop(box), second.crop(box)
    if kind == "走動":  # 一個占畫面約 1%～4% 的東西換了位置
        size = r.uniform(0.10, 0.2) * short
        color = tuple(int(c) for c in r.integers(0, 256, 3))
        x, y = r.uniform(0.05, 0.35) * first.width, r.uniform(0.1, 0.7) * first.height
        for img in (first, second):
            if img is second:  # 至少移動自己的寬度，否則兩張等於沒有差別
                x += size * r.uniform(1.0, 2.5)
            ImageDraw.Draw(img).ellipse((x, y, x + size, y + size * 1.2), fill=color)
    second = ImageEnhance.Brightness(second).enhance(r.uniform(0.95, 1.05))
    noise = r.normal(0, 2.5, (second.height, second.width, 1))
    return first, Image.fromarray(np.clip(np.asarray(second) + noise, 0, 255).astype(np.uint8))


def make(sources: Path, output: Path, bursts: Path | None = None, limit: int = 200) -> dict:
    sources, output = sources.resolve(), output.resolve()
    if output.exists() and any(output.iterdir()):
        raise TestsetError(f"{output} 不是空的，請換一個資料夾")
    if output.is_relative_to(sources) or sources.is_relative_to(output):
        raise TestsetError("測試資料不能放在原圖資料夾裡面")
    paths = _images(sources)
    if len(paths) < 2:
        raise TestsetError(f"{sources} 裡找不到足夠的圖片")
    # 依檔名雜湊挑選，重跑時挑到同一批
    paths = sorted(paths, key=lambda p: hashlib.sha1(p.relative_to(sources).as_posix().encode()).digest())[:limit]
    files: list[dict] = []

    def save(im: Image.Image, name: str, jpeg_quality: int, **info) -> None:
        p = output / name
        p.parent.mkdir(parents=True, exist_ok=True)
        im.save(p, "JPEG", quality=jpeg_quality)
        files.append({"file": name, **info})

    used = 0
    for path in paths:
        try:
            im = _open(path)
        except Exception:  # noqa: BLE001 — 壞檔直接跳過，換下一張
            continue
        short = min(im.size)
        if short < 300:
            continue  # 太小的原圖做不出有意義的版本
        sid = f"s{used:04d}"
        used += 1
        save(im, f"scaled/{sid}/original.jpg", 95, set="scaled", source=sid, side=short, quality=95, original=True)
        for side in SIDES:
            if side >= short:
                continue
            k = side / short
            small = im.resize((round(im.width * k), round(im.height * k)), Image.Resampling.LANCZOS)
            for q in QUALITIES:
                save(small, f"scaled/{sid}/{side}_q{q}.jpg", q, set="scaled", source=sid, side=side, quality=q)
        kind = "移動" if used % 2 else "走動"
        seed = int(hashlib.sha1(path.name.encode()).hexdigest()[:8], 16)
        big = im if short <= 1080 else im.resize((round(im.width * 1080 / short), round(im.height * 1080 / short)))
        for n, part in enumerate(_burst(big, seed, kind)):
            save(part, f"burst/{sid}/{n}.jpg", 92, set="burst", source=f"b-{sid}", part=n, kind=kind)
    if used < 2:
        raise TestsetError("短邊 300 以上的原圖不到 2 張，做不出測試資料")

    groups = 0
    if bursts:
        for folder in sorted(p for p in bursts.resolve().iterdir() if p.is_dir()):
            shots = _images(folder)
            if len(shots) < 2:
                continue
            for n, p in enumerate(shots):
                save(_open(p), f"real-burst/{groups:03d}/{n}.jpg", 95, set="burst", source=f"r-{groups:03d}", part=n,
                     kind="真實連拍")
            groups += 1
    (output / MANIFEST).write_text(json.dumps({"files": files}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"files": len(files), "sources": used, "bursts": used + groups}


def evaluate(testset: Path, options: MatchOptions = MatchOptions()) -> dict:
    """「找回」與「誤配」都以分組結果計算：在同一個「重複」組裡才算程式認為是同一張。"""
    files = json.loads((testset / MANIFEST).read_text(encoding="utf-8"))["files"]
    info = {f["file"]: f for f in files}
    out = {"recall": defaultdict(lambda: [0, 0, 0]), "false": [], "burst": defaultdict(lambda: [0, 0, 0]),
           "different_pairs": 0, "review_different": 0}
    for name in ("scaled", "burst"):
        parts = [testset / n for n in (("scaled",) if name == "scaled" else ("burst", "real-burst")) if (testset / n).is_dir()]
        with tempfile.TemporaryDirectory() as tmp:
            con = connect(Path(tmp))
            for folder in parts:
                scan(con, folder, Path(tmp))
            match_images(con, options)
            same, review = _pairs(con, testset, "same"), _pairs(con, testset, "review")
            con.close()
        members = [f for f in files if f["set"] == name]
        if name == "scaled":
            by_source = defaultdict(list)
            for f in members:
                by_source[f["source"]].append(f)
            for group in by_source.values():
                base = next(f for f in group if f.get("original"))
                for f in group:
                    if f is not base:
                        c = out["recall"][f["side"], f["quality"]]
                        key = frozenset((base["file"], f["file"]))
                        c[0] += 1
                        c[1] += key in same
                        c[2] += key in review
            n = len(by_source)
            out["different_pairs"] = n * (n - 1) // 2
            wrong = {frozenset(info[x]["source"] for x in p) for p in same if len({info[x]["source"] for x in p}) == 2}
            out["false"] = sorted(tuple(sorted(w)) for w in wrong)
            out["review_different"] = len({frozenset(info[x]["source"] for x in p) for p in review
                                           if len({info[x]["source"] for x in p}) == 2})
        else:
            by_source = defaultdict(list)
            for f in members:
                by_source[f["source"]].append(f)
            for group in by_source.values():
                for a, b in combinations(group, 2):
                    c = out["burst"][a["kind"]]
                    key = frozenset((a["file"], b["file"]))
                    c[0] += 1
                    c[1] += key in same
                    c[2] += key in review
    total = sum(c[0] for c in out["recall"].values())
    out["overall_recall"] = sum(c[1] for c in out["recall"].values()) / max(total, 1)
    out["false_rate"] = len(out["false"]) / max(out["different_pairs"], 1)
    out["passed"] = out["overall_recall"] >= MIN_RECALL and out["false_rate"] <= MAX_FALSE \
        and not any(c[1] for c in out["burst"].values())
    out["recall"], out["burst"] = dict(out["recall"]), dict(out["burst"])
    return out


def _pairs(con, testset: Path, status: str) -> set[frozenset]:
    groups = defaultdict(list)
    for r in con.execute("""SELECT gm.group_id, ro.path, m.rel_path FROM group_members gm JOIN groups g ON g.id=gm.group_id
                            JOIN media m ON m.id=gm.media_id JOIN roots ro ON ro.id=m.root_id WHERE g.status=?""", (status,)):
        groups[r[0]].append((Path(r[1]) / r[2]).relative_to(testset.resolve()).as_posix())
    return {frozenset(p) for g in groups.values() for p in combinations(g, 2)}


def to_markdown(r: dict) -> str:
    def pct(a: int, b: int) -> str:
        return f"{a / b * 100:.1f}%（{a}／{b}）" if b else "沒有資料"

    lines = ["# 第一階段測試結果", "",
             f"**{'通過' if r['passed'] else '未通過'}**：找回 {r['overall_recall'] * 100:.2f}%（標準 {MIN_RECALL * 100:.0f}%），"
             f"誤配 {r['false_rate'] * 100:.3f}%（標準不超過 {MAX_FALSE * 100:.1f}%）。", "",
             "## 找回率", "", "| 短邊 | JPEG 品質 | 判為重複 | 列為待確認 |", "| --- | --- | --- | --- |"]
    for (side, q), (n, hit, rev) in sorted(r["recall"].items(), reverse=True):
        lines.append(f"| {side} | {q} | {pct(hit, n)} | {rev} |")
    lines += ["", "## 不同圖片", "", f"- 兩兩相比 {r['different_pairs']} 對，誤判為重複 {len(r['false'])} 對，"
              f"列為待確認 {r['review_different']} 對。", "", "## 連拍（不該當成同一張）", "",
              "| 類型 | 對數 | 誤判為重複 | 列為待確認 |", "| --- | --- | --- | --- |"]
    for kind, (n, hit, rev) in sorted(r["burst"].items()):
        lines.append(f"| {kind} | {n} | {hit} | {rev} |")
    return "\n".join(lines) + "\n"
