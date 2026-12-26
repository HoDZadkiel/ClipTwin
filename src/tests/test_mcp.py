from __future__ import annotations

import asyncio
import contextlib
import json
import sys
import time
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters, stdio_client

from cliptwin import jobs, report, winpath
from cliptwin.db import connect
from cliptwin.mcp_server import SOURCE, client_config
from tests.test_scan_match import add


def talk(home, script, *args):
    """啟動真的 `cliptwin mcp` 行程，用官方用戶端透過 stdio 對話。"""
    async def main():
        params = StdioServerParameters(command=sys.executable, args=["-m", "cliptwin", "mcp", *args], cwd=Path(__file__).parents[1],
                                       env={"CLIPTWIN_HOME": str(home), "PYTHONPATH": str(Path(__file__).parents[1])})
        async with stdio_client(params) as streams, ClientSession(*streams) as s:
            await s.initialize()

            async def call(name, **kw):
                r = await s.call_tool(name, kw)
                text = r.content[0].text
                return text if r.is_error else json.loads(text)
            return await script(s, call)
    return asyncio.run(asyncio.wait_for(main(), 60))


@pytest.fixture
def library(home, pics):
    add(pics, "大 圖.png", 1)
    add(pics, "half.jpg", 1, 0.5)
    add(pics, "tiny.jpg", 1, 0.13)
    add(pics, "b.png", 2)
    con = connect(home)
    con.execute("INSERT INTO roots(path) VALUES (?)", (str(pics.resolve()),))
    con.commit()
    yield pics
    con.close()


def test_agent_scans_and_queries(home, library):
    async def script(s, call):
        assert [t.name for t in (await s.list_tools()).tools] == ["cliptwin_query", "cliptwin_scan"]
        assert (await call("cliptwin_query"))["counts"]["images"] == 0
        st = await call("cliptwin_scan", wait_seconds=30)
        assert st["job"]["state"] == "done" and st["counts"]["images"] == 4
        got = await call("cliptwin_query", view="groups", kind="same")
        files = got["groups"][0]["files"]
        assert files[0]["keep"] and files[0]["path"] == str(library.resolve() / "大 圖.png")
        one = await call("cliptwin_query", view="group", group_id=got["groups"][0]["id"])
        assert one["files"][1]["evidence"]["distance"] <= 36
        assert "找不到群組" in await call("cliptwin_query", view="group", group_id="x")
        return await call("cliptwin_query", view="groups", limit=1)
    page = talk(home, script)
    assert page["total"] >= 1 and ("next_offset" in page) == (page["total"] > 1)


def test_agent_cannot_widen_folders(home, library, tmp_path):
    other = tmp_path / "私人"
    other.mkdir()

    async def script(s, call):
        assert "不在清單裡" in await call("cliptwin_scan", folders=[str(other)])
        assert "不在清單裡" in await call("cliptwin_scan", folders=[str(library / "..")])
    talk(home, script)
    assert len(report.folders(connect(home))) == 1


def test_judging_needs_opt_in_and_is_marked(home, library):
    async def scan(s, call):
        await call("cliptwin_scan", wait_seconds=30)
        gid = (await call("cliptwin_query", view="groups", kind="same"))["groups"][0]["id"]
        with contextlib.suppress(Exception):
            assert not isinstance(await call("cliptwin_judge", group_id=gid, duplicate=False), dict)
        return gid
    gid = talk(home, scan)
    assert report.judgments(connect(home)) == []

    async def judge(s, call):
        assert (await call("cliptwin_judge", group_id=gid, duplicate=False))["recorded"] == 1
        return await call("cliptwin_query", view="judgments")
    assert talk(home, judge, "--allow-judge")["judgments"][0]["by"] == "agent"


def test_server_stays_responsive_and_stops_with_client(home, library, monkeypatch):
    con = connect(home)
    with jobs.Job(con, "命令列") as job:
        async def script(s, call):
            t = time.monotonic()
            waiting = asyncio.create_task(call("cliptwin_scan", wait_seconds=30))
            assert "正在執行" in await waiting
            assert (await call("cliptwin_query"))["job"]["source"] == "命令列"
            return time.monotonic() - t
        assert talk(home, script) < 10
        job.update("還在", 1, 2)


def test_abandon_marks_stopped_immediately(home, library, monkeypatch):
    monkeypatch.setattr(jobs, "run_scans", lambda *a, **k: (time.sleep(3), ([], []))[1])
    bg = jobs.Background(home, SOURCE, [library])
    con = connect(home)
    assert jobs.current(con)["state"] == "running"
    bg.abandon("關閉")
    assert jobs.current(con)["state"] == "stopped"
    with jobs.Job(con, "命令列"):  # 不必等一分鐘就能再掃
        pass
    bg.thread.join()


def test_old_database_is_upgraded(tmp_path):
    import sqlite3

    from cliptwin.db import MIGRATIONS

    old = sqlite3.connect(tmp_path / "cliptwin.db")
    old.executescript(MIGRATIONS[0] + ";PRAGMA user_version=1;INSERT INTO judgments VALUES ('a','b',1,'2026-12-26T00:00:00+00:00');")
    old.close()
    assert connect(tmp_path).execute("SELECT source FROM judgments").fetchone()[0] == "user"


def test_client_config_is_valid(home):
    text = client_config(True, home)
    entry = json.loads(text[text.index("{"):])["mcpServers"]["cliptwin"]
    assert entry["args"][-4:] == ["mcp", "--allow-judge", "--data-dir", str(home)]


def test_path_edit_keeps_everything_else():
    here = r"C:\Users\王 小明\AppData\Local\Programs\ClipTwin"
    old = r"%USERPROFILE%\bin;C:\a b;;C:\long" + "x" * 3000
    new = winpath.edit(old, here, True)
    assert new == old + ";" + here
    assert winpath.edit(new, here.upper() + "\\", True) == new
    assert winpath.edit(new, here, False) == old
    assert winpath.edit("", here, True) == here
    assert winpath.edit(old, here, False) == old
