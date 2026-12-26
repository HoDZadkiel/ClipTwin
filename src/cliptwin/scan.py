"""掃描資料夾，建立圖片特徵。對被掃描的資料夾只讀不寫。"""

from __future__ import annotations

import os
import stat
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from sqlite3 import Connection

import xxhash

from cliptwin.decode import HEIC_EXTS, HEIC_OK, IMAGE_EXTS, VIDEO_EXTS, DecodeError, decode_image
from cliptwin.hashing import FEATURE_VERSION, frame_features

# 回收桶、快照、NAS 縮圖與 FileAtlas 的安全移除目錄：裡面的檔案不是使用者的正本
SKIP_DIRS = frozenset({
    "@eadir", "#recycle", "@recycle", ".recycle", "$recycle.bin", ".trashes", ".trash", "#snapshot",
    "@recently-snapshot", ".snapshot", ".zfs", "system volume information", ".fileatlasdelete", ".thumbnails",
    "node_modules", ".git",
})
MAX_FILE = 1024 * 1024 * 1024  # 單張圖片超過 1 GiB 視為異常
COMMIT_EVERY = 64
NETWORK_ERROR_LIMIT = 10  # 連續讀取失敗這麼多次，就當作磁碟或網路斷線


class ScanAborted(Exception):
    """來源資料夾不可靠（不存在、斷線、突然變空），已停止；既有資料不變。"""


@dataclass(slots=True)
class ScanResult:
    seen: int = 0
    unchanged: int = 0
    reused: int = 0      # 內容已有特徵（搬移、改名、相同檔案）
    extracted: int = 0
    failed: int = 0
    missing: int = 0
    videos: int = 0      # 第二階段才處理
    heic_skipped: int = 0
    walk_errors: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _Found:
    path: str
    rel: str
    size: int
    mtime_ns: int


@dataclass(slots=True)
class _Done:
    found: _Found
    content_hash: str | None = None
    row: tuple | None = None
    error: str | None = None
    io_error: bool = False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _walk(root: Path, skip: Path, res: ScanResult) -> Iterator[_Found]:
    stack = [str(root)]
    while stack:
        folder = stack.pop()
        try:
            with os.scandir(folder) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as exc:
            res.walk_errors.append(f"{folder}: {exc}")
            continue
        for e in entries:
            try:
                if e.is_symlink():
                    continue  # 不跟隨連結，避免繞圈或跑出資料夾
                if e.is_dir(follow_symlinks=False):
                    if e.name.lower() not in SKIP_DIRS and Path(e.path) != skip:
                        stack.append(e.path)
                    continue
                ext = e.name.rpartition(".")[2].lower() if "." in e.name else ""
                if ext in VIDEO_EXTS:
                    res.videos += 1
                    continue
                if ext in HEIC_EXTS and not HEIC_OK:
                    res.heic_skipped += 1
                    continue
                if ext not in IMAGE_EXTS and ext not in HEIC_EXTS:
                    continue
                st = e.stat(follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode):
                    continue
            except OSError as exc:
                res.walk_errors.append(f"{e.path}: {exc}")
                continue
            rel = os.path.relpath(e.path, root).replace(os.sep, "/")
            yield _Found(e.path, rel, st.st_size, st.st_mtime_ns)


def _extract(f: _Found, known: Callable[[str], bool]) -> _Done:
    done = _Done(f)
    try:
        if f.size > MAX_FILE:
            raise DecodeError(f"檔案 {f.size / 2**20:.0f} MiB 超過上限")
        with open(f.path, "rb") as fh:
            data = fh.read()
            st = os.fstat(fh.fileno())
        if (st.st_size, st.st_mtime_ns) != (f.size, f.mtime_ns) or len(data) != f.size:
            raise OSError("讀取期間檔案被改動")
        digest = xxhash.xxh3_128_hexdigest(data)
        if not known(digest):
            img = decode_image(data)
            frames = frame_features(img.gray[None]).tobytes()
            done.row = (digest, FEATURE_VERSION, "image", img.width, img.height, img.format, frames, img.thumb)
        done.content_hash = digest
    except DecodeError as exc:
        done.error = str(exc)
    except OSError as exc:
        done.error, done.io_error = str(exc), True
    except MemoryError:
        done.error = "記憶體不足"
    return done


def check_root(con: Connection, root: Path) -> Path:
    """回傳正規化後的路徑。資料夾互相包含時拒絕：同一個檔案會被算兩次，誤報成重複。"""
    root = root.resolve()
    if not root.is_dir():
        raise ScanAborted(f"找不到資料夾：{root}")
    for r in con.execute("SELECT path FROM roots WHERE path<>?", (str(root),)):
        other = Path(r["path"])
        if root.is_relative_to(other):
            raise ScanAborted(f"{root} 已經包含在清單的 {other} 裡，直接掃描 {other} 就好")
        if other.is_relative_to(root):
            raise ScanAborted(f"{root} 包含了清單裡的 {other}，請先從清單移除 {other}")
    return root


def scan(con: Connection, root: Path, data_dir: Path, workers: int = 4, allow_empty: bool = False,
         progress: Callable[[ScanResult], None] | None = None) -> ScanResult:
    root = check_root(con, root)
    res = ScanResult()
    con.execute("INSERT INTO roots(path) VALUES (?) ON CONFLICT(path) DO NOTHING", (str(root),))
    root_id = con.execute("SELECT id FROM roots WHERE path=?", (str(root),)).fetchone()[0]
    con.commit()

    if progress:
        progress(res)
    found = list(_walk(root, data_dir.resolve(), res))
    res.seen = len(found)
    old = {r["rel_path"]: r for r in con.execute(
        "SELECT m.*, f.version FROM media m LEFT JOIN features f USING (content_hash) WHERE root_id=?", (root_id,))}
    if not found and any(not r["missing"] for r in old.values()) and not allow_empty:
        raise ScanAborted(f"{root} 裡找不到任何圖片，但上次有 {len(old)} 張。磁碟可能沒掛載，已保留原有資料；"
                          "確定真的清空了請加 --allow-empty")
    failed = {r["rel_path"]: r for r in con.execute(
        "SELECT * FROM job_errors WHERE root_id=? AND retry=0", (root_id,))}

    todo: list[_Found] = []
    for f in found:
        r, e = old.get(f.rel), failed.get(f.rel)
        if r and r["content_hash"] and (r["size"], r["mtime_ns"]) == (f.size, f.mtime_ns) \
                and r["version"] == FEATURE_VERSION:
            res.unchanged += 1
            if r["missing"]:
                con.execute("UPDATE media SET missing=0 WHERE id=?", (r["id"],))
        elif e and (e["size"], e["mtime_ns"]) == (f.size, f.mtime_ns):
            res.failed += 1
        else:
            todo.append(f)

    known = {r[0] for r in con.execute("SELECT content_hash FROM features WHERE version=?", (FEATURE_VERSION,))}
    io_streak = 0
    try:
        with ThreadPoolExecutor(max(1, workers)) as pool:
            for i, done in enumerate(_bounded(pool, todo, known.__contains__, max(1, workers) * 4), 1):
                io_streak = io_streak + 1 if done.io_error else 0
                if io_streak >= NETWORK_ERROR_LIMIT:
                    raise ScanAborted(f"連續 {io_streak} 個檔案讀取失敗，磁碟或網路可能斷線。"
                                      f"已完成的部分已存檔，恢復後再掃描會接著做。最後的錯誤：{done.error}")
                _store(con, root_id, done, res)
                if done.row:
                    known.add(done.row[0])
                if i % COMMIT_EVERY == 0:
                    con.commit()
                if progress:
                    progress(res)
    finally:
        con.commit()

    if not res.walk_errors:  # 有資料夾列不出來時，不能把底下的檔案當成已消失
        current = {f.rel for f in found}
        gone = [r["id"] for rel, r in old.items() if rel not in current and not r["missing"]]
        con.executemany("UPDATE media SET missing=1 WHERE id=?", [(i,) for i in gone])
        con.executemany("DELETE FROM job_errors WHERE root_id=? AND rel_path=?", [
            (root_id, r[0]) for r in con.execute("SELECT rel_path FROM job_errors WHERE root_id=?", (root_id,)).fetchall()
            if r[0] not in current])
        res.missing = len(gone)
    con.execute("UPDATE roots SET last_scan=? WHERE id=?", (_now(), root_id))
    con.commit()
    if progress:
        progress(res)
    return res


def _bounded(pool: ThreadPoolExecutor, todo: list[_Found], known: Callable[[str], bool], window: int) -> Iterator[_Done]:
    """同時在處理的檔案數有上限，十萬張圖也不會把全部結果堆在記憶體。依原順序交回。"""
    pending: list[Future[_Done]] = []
    it = iter(todo)
    try:
        for f in it:
            pending.append(pool.submit(_extract, f, known))
            if len(pending) >= window:
                yield pending.pop(0).result()
        while pending:
            yield pending.pop(0).result()
    finally:
        for p in pending:
            p.cancel()


def _store(con: Connection, root_id: int, done: _Done, res: ScanResult) -> None:
    f = done.found
    if done.error is not None:
        res.failed += 1
        con.execute("INSERT OR REPLACE INTO job_errors VALUES (?,?,?,?,?,?,?,?)",
                    (root_id, f.rel, "read" if done.io_error else "decode", done.error, f.size, f.mtime_ns,
                     int(done.io_error), _now()))
        if done.io_error:
            return  # 暫時讀不到：保留舊資料
        con.execute("DELETE FROM media WHERE root_id=? AND rel_path=?", (root_id, f.rel))
        return
    if done.row:
        res.extracted += 1
        con.execute("""INSERT OR REPLACE INTO features(content_hash, version, kind, width, height, format, frames, thumb)
                       VALUES (?,?,?,?,?,?,?,?)""", done.row)
    else:
        res.reused += 1
    con.execute("""INSERT INTO media(root_id, rel_path, kind, size, mtime_ns, content_hash) VALUES (?,?,'image',?,?,?)
                   ON CONFLICT(root_id, rel_path) DO UPDATE SET kind='image', size=excluded.size,
                   mtime_ns=excluded.mtime_ns, content_hash=excluded.content_hash, missing=0""",
                (root_id, f.rel, f.size, f.mtime_ns, done.content_hash))
    con.execute("DELETE FROM job_errors WHERE root_id=? AND rel_path=?", (root_id, f.rel))
