"""查詢結果：命令列、匯出與對照網頁共用。"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from sqlite3 import Connection

from cliptwin.db import pair

STATUS_TEXT = {"same": "重複", "review": "待確認"}


def groups(con: Connection, status: str | None = None, limit: int | None = None, offset: int = 0) -> list[dict]:
    """依可省下的空間由大到小排列。"""
    sql = """SELECT g.id, g.stage, g.status, SUM(CASE gm.keep WHEN 1 THEN 0 ELSE m.size END) AS extra
             FROM groups g JOIN group_members gm ON gm.group_id=g.id JOIN media m ON m.id=gm.media_id
             WHERE (? IS NULL OR g.status=?) GROUP BY g.id ORDER BY g.status DESC, extra DESC, g.id LIMIT ? OFFSET ?"""
    rows = con.execute(sql, (status, status, -1 if limit is None else limit, offset)).fetchall()
    return [_group(con, r) for r in rows]


def group(con: Connection, gid: str) -> dict | None:
    r = con.execute("""SELECT g.id, g.stage, g.status, SUM(CASE gm.keep WHEN 1 THEN 0 ELSE m.size END) AS extra
                       FROM groups g JOIN group_members gm ON gm.group_id=g.id JOIN media m ON m.id=gm.media_id
                       WHERE g.id=? GROUP BY g.id""", (gid,)).fetchone()
    return _group(con, r) if r else None


def _group(con: Connection, r) -> dict:
    members = [dict(m) for m in con.execute("""
        SELECT m.id, ro.path AS root, m.rel_path, m.size, m.content_hash AS hash, f.width, f.height, f.format,
               gm.keep, gm.reason
        FROM group_members gm JOIN media m ON m.id=gm.media_id JOIN roots ro ON ro.id=m.root_id
        JOIN features f ON f.content_hash=m.content_hash
        WHERE gm.group_id=? ORDER BY gm.keep DESC, f.width*f.height DESC, m.size DESC, m.rel_path""", (r["id"],))]
    lead = next(m for m in members if m["keep"])["hash"]
    for m in members:
        m["keep"] = bool(m["keep"])
        e = con.execute("SELECT distance, detail FROM matches WHERE stage=? AND a=? AND b=?",
                        (r["stage"], *pair(lead, m["hash"]))).fetchone() if m["hash"] != lead else None
        m["evidence"] = {"distance": e["distance"], **json.loads(e["detail"])} if e else None
    others = {m["hash"] for m in members} - {lead}
    judged = sum(1 for h in others if con.execute("SELECT 1 FROM judgments WHERE a=? AND b=? AND duplicate=1",
                                                  pair(lead, h)).fetchone())
    return {"id": r["id"], "stage": r["stage"], "status": r["status"], "extra_bytes": r["extra"],
            "exact_only": not others, "confirmed": bool(others) and judged == len(others), "members": members}


def counts(con: Connection) -> dict:
    c = {k: 0 for k in STATUS_TEXT} | dict(con.execute("SELECT status, COUNT(*) FROM groups GROUP BY status").fetchall())
    c["images"] = con.execute("SELECT COUNT(*) FROM media WHERE missing=0").fetchone()[0]
    c["errors"] = con.execute("SELECT COUNT(*) FROM job_errors").fetchone()[0]
    return c


def full_path(m: dict) -> str:
    return str(Path(m["root"]) / m["rel_path"])


def judge_group(con: Connection, gid: str, duplicate: bool, member: int | None = None, source: str = "user") -> int:
    """把組內的檔案（或其中一個）標記為和「建議保留」那張是／不是同一張，並立刻重新分組。"""
    from cliptwin.match import regroup

    g = group(con, gid)
    if g is None:
        raise LookupError(f"找不到群組 {gid}，可能已經重新分組")
    if member is not None and not 0 <= member < len(g["members"]):
        raise LookupError(f"群組 {gid} 沒有第 {member + 1} 個檔案")
    lead = g["members"][0]["hash"]
    targets = g["members"][1:] if member is None else [g["members"][member]]
    others = {m["hash"] for m in targets} - {lead}
    if not others:
        raise LookupError("這些檔案的內容完全相同，不需要判斷")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    con.executemany("INSERT OR REPLACE INTO judgments(a, b, duplicate, decided_at, source) VALUES (?,?,?,?,?)",
                    [(*pair(lead, h), int(duplicate), now, source) for h in sorted(others)])
    regroup(con)
    return len(others)


def judgments(con: Connection) -> list[dict]:
    def one(h: str) -> dict | None:
        r = con.execute("""SELECT m.id, ro.path AS root, m.rel_path, f.width, f.height, m.size FROM media m
                           JOIN roots ro ON ro.id=m.root_id JOIN features f USING (content_hash)
                           WHERE content_hash=? AND missing=0 LIMIT 1""", (h,)).fetchone()
        return dict(r) if r else None
    return [{"a": r["a"], "b": r["b"], "duplicate": bool(r["duplicate"]), "decided_at": r["decided_at"], "source": r["source"],
             "files": [one(r["a"]), one(r["b"])]}
            for r in con.execute("SELECT * FROM judgments ORDER BY decided_at DESC, a, b LIMIT 500")]


def undo_judgment(con: Connection, a: str, b: str) -> bool:
    from cliptwin.match import regroup

    n = con.execute("DELETE FROM judgments WHERE a=? AND b=?", pair(a, b)).rowcount
    regroup(con)
    return n > 0


def folders(con: Connection) -> list[dict]:
    return [dict(r) for r in con.execute("""SELECT ro.id, ro.path, ro.last_scan, COUNT(m.id) AS images
        FROM roots ro LEFT JOIN media m ON m.root_id=ro.id AND m.missing=0 GROUP BY ro.id ORDER BY ro.id""")]


def remove_folder(con: Connection, path: str) -> bool:
    """只從清單與索引移除；資料夾裡的檔案不受影響。特徵保留，重新加入時不必重算。"""
    from cliptwin.match import regroup

    n = con.execute("DELETE FROM roots WHERE path=?", (path,)).rowcount
    regroup(con)
    return n > 0


def errors(con: Connection) -> list[dict]:
    return [dict(r) for r in con.execute("""SELECT ro.path AS root, e.rel_path, e.step, e.message, e.at
        FROM job_errors e JOIN roots ro ON ro.id=e.root_id ORDER BY ro.id, e.rel_path LIMIT 1000""")]


def to_json(rows: list[dict]) -> str:
    return json.dumps(rows, ensure_ascii=False, indent=2)


def to_csv(rows: list[dict]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["群組", "狀態", "建議保留", "檔案", "寬", "高", "大小（bytes）", "格式", "說明", "雜湊距離"])
    for g in rows:
        for m in g["members"]:
            path = full_path(m)
            if path[:1] in "=+-@":  # 避免試算表把檔名當公式
                path = "'" + path
            w.writerow([g["id"], STATUS_TEXT[g["status"]], "是" if m["keep"] else "", path, m["width"], m["height"],
                        m["size"], m["format"], m["reason"], m["evidence"]["distance"] if m["evidence"] else ""])
    return out.getvalue()
