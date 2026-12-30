"""第一階段比對：找出同一張圖的不同解析度版本，分組並建議保留哪一張。

1. 全畫面雜湊兩兩比對，距離在門檻內且長寬比相近的列為候選
2. 候選以縮圖複核（verify.py），分成 same／review／near
3. 每組以像素最多的那張為代表，其他張必須和代表是同一張才進組，避免 A≈B、B≈C 一路串成錯的大組
4. 待確認也以代表分組，每張圖只問一次；標記不是之後，才換下一個可能的代表
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from sqlite3 import Connection

import numpy as np

from cliptwin.db import pair
from cliptwin.decode import thumb_gray
from cliptwin.hashing import FEATURE_VERSION, FRAME, hamming
from cliptwin.verify import NEAR, REVIEW, SAME, VERIFY_VERSION, Limits, judge, pixel_diff

STAGE = 1
CHUNK = 2048
AS_ALIKE = 0.02  # 細部差異相差不到這麼多，就當作一樣像


@dataclass(frozen=True, slots=True)
class MatchOptions:
    max_distance: int = 36       # 256 位元中最多幾個不同；只決定要不要複核，不直接判定
    aspect_tolerance: float = 0.02
    min_quality: int = 5         # 畫面幾乎沒有內容（純色）時，雜湊沒有意義，只認完全相同的檔案
    limits: Limits = field(default_factory=Limits)

    def version(self) -> str:
        payload = json.dumps([FEATURE_VERSION, VERIFY_VERSION, asdict(self)], sort_keys=True)
        return hashlib.sha1(payload.encode()).hexdigest()[:16]


@dataclass(slots=True)
class MatchResult:
    images: int = 0
    candidates: int = 0
    verified: int = 0  # 這次真的重算的候選
    same_groups: int = 0
    review_groups: int = 0
    near_pairs: int = 0


@dataclass(slots=True)
class _Item:
    hash: str
    width: int
    height: int
    media: list  # 內容相同的所有檔案


def _load(con: Connection) -> tuple[list[_Item], np.ndarray]:
    files = defaultdict(list)
    for r in con.execute("SELECT * FROM media WHERE missing=0 AND kind='image' AND content_hash IS NOT NULL"):
        files[r["content_hash"]].append(r)
    items, frames = [], []
    for r in con.execute("SELECT content_hash, width, height, frames FROM features WHERE kind='image' AND version=? "
                         "ORDER BY content_hash", (FEATURE_VERSION,)):
        if r["content_hash"] in files:
            items.append(_Item(r["content_hash"], r["width"], r["height"], files[r["content_hash"]]))
            frames.append(r["frames"])
    return items, np.frombuffer(b"".join(frames), FRAME)


def find_candidates(items: list[_Item], frames: np.ndarray, opt: MatchOptions,
                    progress: Callable[[str, int, int], None] | None = None) -> list[tuple[int, int, int]]:
    """回傳 (i, j, 距離)，i < j。直接兩兩比對：實測三萬張 16 秒，
    依此推算十萬張約三分鐘，還不需要額外的索引套件。"""
    if len(items) < 2:
        return []
    usable = np.flatnonzero(frames["quality"] >= opt.min_quality)
    whole = frames["whole"][usable]
    aspect = np.log([items[i].width / items[i].height for i in usable])
    # 小圖四捨五入後長寬比會偏，容許多一個像素
    slack = opt.aspect_tolerance + np.array([1.0 / min(items[i].width, items[i].height) for i in usable])
    out = []
    for s in range(0, len(usable), CHUNK):
        if progress:
            progress("比對雜湊", s, len(usable))
        a = whole[s:s + CHUNK]
        for t in range(s, len(usable), CHUNK):
            d = hamming(a[:, None], whole[None, t:t + CHUNK])
            ii, jj = np.nonzero(d <= opt.max_distance)
            dist = d[ii, jj]
            ii, jj = ii + s, jj + t
            ok = (ii < jj) & (np.abs(aspect[ii] - aspect[jj]) <= np.maximum(slack[ii], slack[jj]))
            out += zip(usable[ii[ok]].tolist(), usable[jj[ok]].tolist(), dist[ok].tolist())
    return out


def match_images(con: Connection, opt: MatchOptions = MatchOptions(),
                 progress: Callable[[str, int, int], None] | None = None) -> MatchResult:
    """比對並存下每一對的結果，最後重新分組。已複核過的配對沿用舊結果。"""
    items, frames = _load(con)
    cands = find_candidates(items, frames, opt, progress)
    version = opt.version()
    cached = {(r["a"], r["b"]) for r in con.execute(
        "SELECT a, b FROM matches WHERE stage=? AND version=?", (STAGE, version))}
    thumbs: dict[str, np.ndarray] = {}

    def thumb(h: str) -> np.ndarray:
        if h not in thumbs:
            if len(thumbs) > 512:
                thumbs.clear()
            thumbs[h] = thumb_gray(con.execute("SELECT thumb FROM features WHERE content_hash=?", (h,)).fetchone()[0])
        return thumbs[h]

    current, rows = set(), []
    for n, (i, j, dist) in enumerate(cands, 1):
        key = pair(items[i].hash, items[j].hash)
        current.add(key)
        if key not in cached:
            p = pixel_diff(thumb(items[i].hash), thumb(items[j].hash), opt.limits)
            detail = json.dumps({k: round(x, 3) for k, x in asdict(p).items()})
            rows.append((*key, STAGE, judge(p, opt.limits), dist, detail, version))
        if progress and n % 20 == 0:
            progress("複核", n, len(cands))
    con.executemany("INSERT OR REPLACE INTO matches VALUES (?,?,?,?,?,?,?)", rows)
    stale = [tuple(k) for k in con.execute("SELECT a, b FROM matches WHERE stage=?", (STAGE,)) if tuple(k) not in current]
    con.executemany("DELETE FROM matches WHERE stage=? AND a=? AND b=?", [(STAGE, *k) for k in stale])
    res = regroup(con, items)
    res.candidates, res.verified = len(cands), len(rows)
    return res


def regroup(con: Connection, items: list[_Item] | None = None) -> MatchResult:
    """依存下的比對結果與使用者的判斷重新分組；不重算雜湊距離，判斷完立刻可用。"""
    items = _load(con)[0] if items is None else items
    index = {it.hash: i for i, it in enumerate(items)}
    verdicts: dict[tuple[int, int], str] = {}
    fine: dict[tuple[int, int], float] = {}  # 越小越像；使用者說是重複的最優先
    for table, column in (("matches WHERE stage=1", "verdict, COALESCE(json_extract(detail, '$.fine'), 0) AS fine"),
                          ("judgments", "CASE duplicate WHEN 1 THEN 'same' ELSE 'no' END AS verdict, -1 AS fine")):
        for r in con.execute(f"SELECT a, b, {column} FROM {table}"):  # 判斷在後，蓋過程式的結果
            if r["a"] in index and r["b"] in index:
                i, j = sorted((index[r["a"]], index[r["b"]]))
                verdicts[i, j], fine[i, j] = r["verdict"], r["fine"]
    res = MatchResult(images=sum(len(i.media) for i in items), near_pairs=sum(v == NEAR for v in verdicts.values()))
    _group(con, items, verdicts, fine, res)
    con.commit()
    return res


def _group(con: Connection, items: list[_Item], verdicts: dict[tuple[int, int], str],
           fine: dict[tuple[int, int], float], res: MatchResult) -> None:
    adj: dict[int, dict[int, str]] = defaultdict(dict)
    for (i, j), v in verdicts.items():
        adj[i][j] = adj[j][i] = v
    con.execute("DELETE FROM groups WHERE stage=?", (STAGE,))

    def rank(i: int) -> tuple:
        return (-items[i].width * items[i].height, -max(m["size"] for m in items[i].media), items[i].hash)

    leader: dict[int, int] = {}
    groups: dict[int, list[int]] = {}
    for i in sorted(range(len(items)), key=rank):
        # 只能加入「和代表是同一張」的組；有多組時選明顯最像的代表（縮到很小的截圖會同時像好幾張），
        # 一樣像就選像素最多的
        homes = [g for g, v in adj[i].items() if v == SAME and leader.get(g) == g] if i in adj else []
        if homes:
            unlike = {g: fine[min(g, i), max(g, i)] for g in homes}
            homes = [g for g in homes if unlike[g] <= min(unlike.values()) + AS_ALIKE]
        leader[i] = min(homes, key=rank) if homes else i
        groups.setdefault(leader[i], []).append(i)
    for members in groups.values():
        if sum(len(items[m].media) for m in members) > 1:
            _save(con, items, members, SAME)
            res.same_groups += 1

    # 待確認：以兩邊的代表呈現；其中一邊的成員已判斷過不是，就不再問。
    # 每個代表只歸到順位最前的那一組，一批相似的截圖才不會兩兩各列一組
    host: dict[int, int] = {}
    for (i, j), v in verdicts.items():
        a, b = sorted((leader[i], leader[j]), key=rank)
        if v == REVIEW and a != b and adj[a].get(b) not in ("no", NEAR):
            host[b] = min(host.get(b, a), a, key=rank)
    review = defaultdict(list)
    for b in sorted(host, key=rank):
        review[host[b]].append(b)
    for a, members in review.items():
        _save(con, items, [a, *members], REVIEW)
        res.review_groups += 1


def _save(con: Connection, items: list[_Item], members: list[int], status: str) -> None:
    key = ",".join(sorted(items[m].hash for m in members))
    gid = hashlib.sha1(f"{STAGE}:{status}:{key}".encode()).hexdigest()[:10]
    con.execute("INSERT OR REPLACE INTO groups VALUES (?,?,?)", (gid, STAGE, status))
    best = items[members[0]]
    for n, m in enumerate(members):
        # 內容完全相同的檔案中，建議保留最早的那份
        for k, f in enumerate(sorted(items[m].media, key=lambda r: (r["mtime_ns"], r["rel_path"]))):
            keep = n == 0 and k == 0
            if keep:
                reason = "像素最多" if any(items[x].width * items[x].height < best.width * best.height
                                       for x in members) else ("檔案最大" if len(members) > 1 else "最早的一份")
            elif k > 0:
                reason = "內容完全相同"
            else:
                reason = "解析度較低" if items[m].width * items[m].height < best.width * best.height else "同尺寸，重新存檔"
            con.execute("INSERT INTO group_members VALUES (?,?,?,?)", (gid, f["id"], int(keep), reason))
