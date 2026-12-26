"""掃描與比對的執行。命令列與 UI 都從這裡啟動，進度寫進資料庫，所以兩邊看得到同一個工作，
也不會同時跑兩個。"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from cliptwin.match import MatchResult, match_images
from cliptwin.scan import ScanAborted, ScanResult, scan

STALE_AFTER = 60  # 心跳超過這麼久沒更新，視為上一個行程已經中斷
BEAT = 0.5


class JobBusy(Exception):
    """已有掃描或比對在進行。"""


class Cancelled(Exception):
    """使用者要求停止；已完成的部分都已存檔。"""


class Job:
    def __init__(self, con: sqlite3.Connection, source: str, on_update: Callable[[str, int, int], None] | None = None):
        self.con, self.source, self.on_update = con, source, on_update
        self.token = uuid.uuid4().hex
        self._last = 0.0

    def __enter__(self) -> Job:
        now = time.time()
        self.con.commit()
        self.con.execute("BEGIN IMMEDIATE")
        try:
            row = self.con.execute("SELECT * FROM job WHERE id=1").fetchone()
            if row and row["state"] == "running" and now - row["heartbeat"] < STALE_AFTER:
                raise JobBusy(f"{row['source']}正在執行：{row['phase']}")
            self.con.execute("INSERT OR REPLACE INTO job VALUES (1,?,?,'running','準備',0,0,'',0,?,?)",
                             (self.token, self.source, now, now))
            self.con.commit()
        except BaseException:
            self.con.rollback()
            raise
        return self

    def update(self, phase: str, done: int, total: int) -> None:
        now = time.time()
        if now - self._last < BEAT:
            return
        self._last = now
        row = self.con.execute("SELECT token, cancel FROM job WHERE id=1").fetchone()
        if row is None or row["token"] != self.token:
            raise Cancelled("另一個行程已接手")
        self.con.execute("UPDATE job SET phase=?, done=?, total=?, heartbeat=? WHERE id=1", (phase, done, total, now))
        self.con.commit()
        if self.on_update:
            self.on_update(phase, done, total)
        if row["cancel"]:
            raise Cancelled("已停止")

    def finish(self, state: str, message: str) -> None:
        self.con.execute("UPDATE job SET state=?, message=?, heartbeat=? WHERE id=1 AND token=?",
                         (state, message, time.time(), self.token))
        self.con.commit()

    def __exit__(self, kind, exc, tb) -> None:
        if kind is None:
            row = self.con.execute("SELECT state FROM job WHERE id=1 AND token=?", (self.token,)).fetchone()
            if row and row["state"] == "running":
                self.finish("done", "")
        elif issubclass(kind, (Cancelled, KeyboardInterrupt)):
            self.finish("stopped", str(exc) or "已停止")
        else:
            self.finish("failed", str(exc) or kind.__name__)


def current(con: sqlite3.Connection) -> dict | None:
    row = con.execute("SELECT source, state, phase, done, total, message, started_at, heartbeat FROM job").fetchone()
    if row is None:
        return None
    job = dict(row)
    if job["state"] == "running" and time.time() - job["heartbeat"] >= STALE_AFTER:
        job["state"], job["message"] = "failed", "上一次執行中斷了，重新掃描會接著做"
    return job


def cancel(con: sqlite3.Connection) -> None:
    con.execute("UPDATE job SET cancel=1 WHERE id=1 AND state='running'")
    con.commit()


def default_workers() -> int:
    return min(8, os.cpu_count() or 4)


def describe_scan(r: ScanResult) -> str:
    text = f"圖片 {r.seen} 張：新算 {r.extracted}、沿用 {r.reused + r.unchanged}、失敗 {r.failed}、已消失 {r.missing}"
    if r.videos:
        text += f"；略過影片 {r.videos} 部（第二階段才支援）"
    if r.heic_skipped:
        text += f"；略過 HEIC {r.heic_skipped} 張（需要安裝 cliptwin[heic]）"
    if r.walk_errors:
        text += f"；{len(r.walk_errors)} 個項目讀不到，例如 {r.walk_errors[0]}"
    return text


def describe_match(r: MatchResult) -> str:
    return f"重複 {r.same_groups} 組、待確認 {r.review_groups} 組；很像但不是同一張的 {r.near_pairs} 對不列入"


def run_scans(con: sqlite3.Connection, data_dir: Path, folders: list[Path], job: Job, workers: int | None = None,
              allow_empty: bool = False) -> tuple[list[tuple[Path, ScanResult]], list[tuple[Path, str]]]:
    """逐一掃描；某個資料夾有問題（沒掛載、斷線）時，記下原因並繼續下一個。"""
    ok, bad = [], []
    for folder in folders:
        def show(r: ScanResult, name: str = folder.name or str(folder)) -> None:
            job.update(f"掃描 {name}", r.unchanged + r.reused + r.extracted + r.failed, r.seen)
        try:
            ok.append((folder, scan(con, folder, data_dir, workers or default_workers(), allow_empty, show)))
        except ScanAborted as exc:
            bad.append((folder, str(exc)))
    return ok, bad


def run_match(con: sqlite3.Connection, job: Job) -> MatchResult:
    return match_images(con, progress=job.update)


class Background:
    """在背景執行緒掃描並比對；UI 與 MCP 共用。已有工作在執行時，建構會丟出 JobBusy。"""

    def __init__(self, data_dir: Path, source: str, folders: list[Path], allow_empty: bool = False) -> None:
        self.data_dir, self.source, self.folders, self.allow_empty = data_dir, source, folders, allow_empty
        self.token = ""
        self._busy: JobBusy | None = None
        started = threading.Event()
        self.thread = threading.Thread(target=self._work, args=(started,), daemon=True, name="cliptwin-job")
        self.thread.start()
        started.wait()
        if self._busy:
            raise self._busy

    def _work(self, started: threading.Event) -> None:
        from cliptwin.db import connect

        con = None
        try:
            con = connect(self.data_dir)
            with Job(con, self.source) as job:
                self.token = job.token
                started.set()
                ok, bad = run_scans(con, self.data_dir, self.folders, job, allow_empty=self.allow_empty)
                r = run_match(con, job)
                lines = [f"{p}：{describe_scan(s)}" for p, s in ok] + [f"{p}：已停止，{why}" for p, why in bad]
                job.finish("failed" if bad else "done", "\n".join([*lines, f"比對：{describe_match(r)}"]))
        except JobBusy as exc:
            self._busy = exc
        except Cancelled:
            pass  # 狀態已由 Job 記下
        except Exception:  # noqa: BLE001 — 訊息已寫進 job，畫面會顯示
            logging.getLogger(__name__).exception("掃描失敗")
        finally:
            started.set()
            if con is not None:
                con.close()

    def abandon(self, message: str) -> None:
        """行程馬上要結束時用：立刻記成已停止，不等執行緒。已存檔的部分下次會接著做。"""
        from cliptwin.db import connect

        if not self.thread.is_alive():
            return
        con = connect(self.data_dir)
        try:
            con.execute("UPDATE job SET state='stopped', message=? WHERE id=1 AND token=? AND state='running'",
                        (message, self.token))
            con.commit()
        finally:
            con.close()
