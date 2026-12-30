"""用公開資料集替第一階段評分，每一版用同一批圖、同一套算法比較。結果記錄在 docs/benchmark.md。

先從 Hugging Face 的 mllmTeam/MobileViews 下載這兩個檔案，放進同一個資料夾：
    MobileViews_Apps_CompleteTraces/Zip_Files/010_748.zip
    MobileViews_Apps_CompleteTraces/Zip_Files/014_822.zip
執行：python src/scripts/public_benchmark.py <資料夾>

圖片只解到暫存資料夾，結束後刪除；不要放進版控。
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import shutil
import tempfile
import time
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from cliptwin import __version__
from cliptwin.db import connect
from cliptwin.match import match_images
from cliptwin.scan import scan
from cliptwin.testset import MANIFEST, evaluate, make

FILES = {  # 010 調整門檻時用過，014 只用來驗證
    "010_748.zip": "66284e3d4ccdbed6b675800b94a736d26fee647145523a34a926e80cf9f192ab",
    "014_822.zip": "65b9b86a5640d4a8fb731633c2ff6684148f0d0f05e34e8171a20b3ff7ae56e1",
}
STATUS_BAR = 80  # 畫面最上方的時間與圖示，不算內容
LEVEL, PIXELS = 40, 500  # 灰階差超過 LEVEL 的像素多於 PIXELS 個，就算內容不同


@lru_cache(maxsize=200)
def pixels(path: str) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))[STATUS_BAR:]


def different(pair: tuple[str, str]) -> bool:
    a, b = map(pixels, pair)
    return a.shape != b.shape or int((np.maximum(a, b) - np.minimum(a, b) > LEVEL).any(2).sum()) > PIXELS


def extract(archive: Path, out: Path) -> dict[str, list[Path]]:
    """只取操作截圖，檔名改成流水號。回傳每個程式的圖。"""
    if hashlib.sha256(archive.read_bytes()).hexdigest() != FILES[archive.name]:
        raise SystemExit(f"{archive.name} 的內容和評分用的版本不同")
    out.mkdir()
    apps = defaultdict(list)
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if "/states/" in n and n.lower().endswith((".jpg", ".png"))]
        for i, name in enumerate(names):
            data = z.read(name)
            with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as im:
                path = out / f"{i:04d}.{im.format.lower()}"
            path.write_bytes(data)
            apps[name.split("/")[0]].append(path)
    return apps


def score(archive: Path) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        apps = extract(archive, tmp / "shots")
        con = connect(tmp / "db")
        start = time.perf_counter()
        scan(con, tmp / "shots", tmp / "db")
        scanned = time.perf_counter()
        res = match_images(con)
        matched = time.perf_counter()
        path = {r["content_hash"]: str(tmp / "shots" / r["rel_path"]) for r in con.execute("SELECT * FROM media")}
        pairs = [(path[a], path[b]) for a, b in con.execute("SELECT a, b FROM matches WHERE verdict='same' ORDER BY a, b")]
        con.close()
        wrong = sum(map(different, pairs))

        picked = tmp / "picked"  # 每個程式隨機一張，做出縮小與壓縮的版本
        picked.mkdir()
        r = random.Random(0)
        for shots in apps.values():
            p = r.choice(shots)
            (picked / p.name).write_bytes(p.read_bytes())
        make(picked, tmp / "set", limit=len(apps))
        shutil.rmtree(tmp / "set" / "burst")  # 只量縮小版，不需要模擬連拍
        manifest = tmp / "set" / MANIFEST
        files = json.loads(manifest.read_text(encoding="utf-8"))["files"]
        manifest.write_text(json.dumps({"files": [f for f in files if f["set"] == "scaled"]}), encoding="utf-8")
        recall = evaluate(tmp / "set")["recall"].values()
        return {"file": archive.name, "images": res.images, "same": len(pairs), "wrong": wrong,
                "same_groups": res.same_groups, "review_groups": res.review_groups,
                "copies": sum(c[0] for c in recall), "found": sum(c[1] for c in recall),
                "review": sum(c[2] for c in recall), "scan_s": scanned - start, "match_s": matched - scanned}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder
    with ProcessPoolExecutor(len(FILES)) as pool:
        rows = list(pool.map(score, [folder / f for f in FILES]))
    print(f"ClipTwin {__version__}\n")
    print("| 檔案 | 圖片 | 判為重複（對） | 其中內容不同 | 重複組 | 待確認組 | 縮小版判為重複 | 縮小版待確認 |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for s in rows:
        print(f"| {s['file']} | {s['images']} | {s['same']} | {s['wrong']} | {s['same_groups']} | {s['review_groups']} | "
              f"{s['found'] / s['copies'] * 100:.2f}%（{s['found']}／{s['copies']}） | {s['review']} |")
    print("\n掃描、比對秒數：" + "；".join(f"{s['file']} {s['scan_s']:.0f}、{s['match_s']:.0f}" for s in rows))


if __name__ == "__main__":
    main()
