"""資料庫（SQLite）。只有本機一個使用者，用標準庫 sqlite3；版本記在 PRAGMA user_version。

- 特徵以內容雜湊為鍵：搬移、改名、內容完全相同的檔案共用一份，不重算。
- frames 是 hashing.FRAME 的原始位元組。圖片只有一筆；第二階段的影片存同一種格式，
  較大時改放資料夾 features/，由 path 指向。
- segments（第二階段）、overlays（第三）、clips（第四）到各階段再用 migration 加入。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

MIGRATIONS = [
    """
    CREATE TABLE roots (
        id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, last_scan TEXT
    );
    CREATE TABLE media (
        id INTEGER PRIMARY KEY,
        root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
        rel_path TEXT NOT NULL,              -- 以 / 分隔
        kind TEXT NOT NULL,                  -- image（第二階段加入 video）
        size INTEGER NOT NULL,
        mtime_ns INTEGER NOT NULL,
        content_hash TEXT,                   -- xxh3-128；NULL 表示讀取失敗
        missing INTEGER NOT NULL DEFAULT 0,  -- 上次完整掃描時找不到
        UNIQUE (root_id, rel_path)
    );
    CREATE INDEX ix_media_hash ON media(content_hash);
    CREATE TABLE features (
        content_hash TEXT PRIMARY KEY,
        version INTEGER NOT NULL,
        kind TEXT NOT NULL,
        width INTEGER NOT NULL, height INTEGER NOT NULL,
        format TEXT NOT NULL,
        duration_ms INTEGER,                 -- 圖片為 NULL
        fps REAL,                            -- 取樣率；圖片為 NULL
        frames BLOB, path TEXT,
        thumb BLOB                           -- JPEG，複核與對照網頁用
    );
    CREATE TABLE matches (
        a TEXT NOT NULL, b TEXT NOT NULL,    -- 內容雜湊，a < b
        stage INTEGER NOT NULL,
        verdict TEXT NOT NULL,               -- same / review / near
        distance INTEGER NOT NULL,
        detail TEXT NOT NULL,                -- JSON
        version TEXT NOT NULL,
        PRIMARY KEY (stage, a, b)
    );
    CREATE TABLE groups (
        id TEXT PRIMARY KEY,                 -- 由成員內容決定，重跑後不變
        stage INTEGER NOT NULL, status TEXT NOT NULL
    );
    CREATE TABLE group_members (
        group_id TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
        media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
        keep INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL,
        PRIMARY KEY (group_id, media_id)
    );
    CREATE TABLE judgments (                 -- 使用者的判斷；重掃、重比對都保留
        a TEXT NOT NULL, b TEXT NOT NULL,
        duplicate INTEGER NOT NULL, decided_at TEXT NOT NULL,
        PRIMARY KEY (a, b)
    );
    CREATE TABLE job_errors (
        root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
        rel_path TEXT NOT NULL, step TEXT NOT NULL, message TEXT NOT NULL,
        size INTEGER, mtime_ns INTEGER,      -- 檔案沒變就不重試
        retry INTEGER NOT NULL,              -- 1 = 讀取問題，下次再試
        at TEXT NOT NULL,
        PRIMARY KEY (root_id, rel_path)
    );
    CREATE TABLE job (                       -- 只有一列：命令列與 UI 共用，同時只跑一個工作
        id INTEGER PRIMARY KEY CHECK (id = 1),
        token TEXT NOT NULL, source TEXT NOT NULL, state TEXT NOT NULL,  -- running / done / stopped / failed
        phase TEXT NOT NULL, done INTEGER NOT NULL, total INTEGER NOT NULL,
        message TEXT NOT NULL, cancel INTEGER NOT NULL DEFAULT 0,
        started_at REAL NOT NULL, heartbeat REAL NOT NULL
    );
    """,
    # 2：分得出判斷是使用者按的，還是 AI 透過 MCP 標的（user / agent）
    "ALTER TABLE judgments ADD COLUMN source TEXT NOT NULL DEFAULT 'user'",
]


def connect(data_dir: Path) -> sqlite3.Connection:
    data_dir.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(data_dir / "cliptwin.db", timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    version = con.execute("PRAGMA user_version").fetchone()[0]
    if version > len(MIGRATIONS):
        raise RuntimeError(f"資料庫版本 {version} 比程式新，請更新 ClipTwin")
    for i in range(version, len(MIGRATIONS)):
        con.executescript(f"BEGIN;{MIGRATIONS[i]};PRAGMA user_version={i + 1};COMMIT;")
    return con


def pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)
