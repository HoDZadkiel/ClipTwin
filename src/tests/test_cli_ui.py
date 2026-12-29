from __future__ import annotations

import contextlib
import json
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import url2pathname

import httpx
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from cliptwin import jobs
from cliptwin.cli import app
from cliptwin.db import connect
from cliptwin.ui.server import create_app
from tests.test_scan_match import add

HOST = "127.0.0.1:5000"
WRITE = {"X-ClipTwin": "1"}


@pytest.fixture
def ui(home):
    client = TestClient(create_app(home, {HOST}, "secret"), base_url=f"http://{HOST}")
    assert client.get("/?t=secret").status_code == 200
    return client


@pytest.fixture
def library(pics):
    add(pics, "a.png", 1)
    add(pics, "half.jpg", 1, 0.5)
    add(pics, "tiny.jpg", 1, 0.13)
    add(pics, "b.png", 2)
    return pics


def cli(home, *args):
    return CliRunner().invoke(app, [*map(str, args)], env={"CLIPTWIN_HOME": str(home)})


def wait(ui):
    for _ in range(200):
        job = ui.get("/api/state").json()["job"]
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("工作沒有結束")


def test_cli_flow(home, library, tmp_path):
    r = cli(home, "run", library)
    assert r.exit_code == 0, r.output
    assert "重複 1 組、待確認 1 組" in r.output
    out = tmp_path / "out.json"
    assert cli(home, "export", "-o", out).exit_code == 0
    groups = json.loads(out.read_text(encoding="utf-8"))
    review = next(g for g in groups if g["status"] == "review")
    assert "雜湊差" in cli(home, "show", review["id"]).output
    assert cli(home, "judge", review["id"], "yes").exit_code == 0
    assert "共 1 組重複、0 組待確認" in cli(home, "list").output
    assert cli(home, "run").exit_code == 0  # 不給資料夾就用清單
    assert cli(home, "match", "--stage", "2").exit_code == 2
    assert cli(home, "scan", tmp_path / "沒有").exit_code == 1


def test_ui_flow_and_cli_share_results(home, library, ui):
    assert ui.post("/api/folders", json={"path": str(library)}, headers=WRITE).status_code == 200
    assert ui.post("/api/run", json={}, headers=WRITE).status_code == 202
    job = wait(ui)
    assert job["state"] == "done" and "重複 1 組" in job["message"]
    g = ui.get("/api/groups?status=review").json()["groups"][0]
    assert ui.post(f"/api/groups/{g['id']}/judge", json={"duplicate": False}, headers=WRITE).json() == {"recorded": 1}
    assert "共 1 組重複、0 組待確認" in cli(home, "list").output
    j = ui.get("/api/judgments").json()[0]
    assert ui.post("/api/judgments/undo", json={"a": j["a"], "b": j["b"]}, headers=WRITE).status_code == 200
    assert ui.get("/api/state").json()["counts"]["review"] == 1
    m = g["members"][0]["id"]
    assert ui.get(f"/thumb/{m}").headers["content-type"] == "image/jpeg"
    assert ui.get(f"/image/{m}").headers["content-type"] == "image/png"
    assert ui.get("/api/export?format=csv").content.startswith(b"\xef\xbb\xbf")
    assert ui.post("/api/folders/remove", json={"path": str(library)}, headers=WRITE).status_code == 200
    assert ui.get("/api/state").json()["counts"]["images"] == 0
    assert (library / "a.png").exists()


def test_ui_requires_session_host_and_header(home, ui):
    stranger = TestClient(create_app(home, {HOST}, "secret"), base_url=f"http://{HOST}")
    assert stranger.get("/api/state").status_code == 401
    assert stranger.get("/?t=wrong").status_code == 403
    assert ui.get("/?t=secret").status_code == 403  # 代碼只能用一次
    assert ui.get("/api/state", headers={"Host": "evil.example"}).status_code == 421
    assert ui.post("/api/stop", json={}).status_code == 403
    assert "default-src 'none'" in ui.get("/").headers["content-security-policy"]
    assert ui.get("/image/999").status_code == 404
    assert ui.get("/static/../server.py").status_code == 404


def test_browse_lists_folders_only(library, ui):
    (library / "子資料夾").mkdir()
    d = ui.get("/api/browse", params={"path": str(library)}).json()
    assert [f["name"] for f in d["folders"]] == ["子資料夾"]


def test_testset_roundtrip(tmp_path):
    from cliptwin.testset import evaluate, make

    src = tmp_path / "src"
    for i in range(6):
        add(src, f"{i}.png", i)
    info = make(src, tmp_path / "ts")
    assert info["sources"] == 6
    r = evaluate(tmp_path / "ts")
    assert r["passed"], r


def test_native_folder_picker_only_in_window(ui, tmp_path):
    assert ui.get("/api/state").json()["native_picker"] is False
    assert ui.post("/api/pick-folder", headers=WRITE).status_code == 404
    ui.app.state.pick_folder = lambda: str(tmp_path)
    assert ui.get("/api/state").json()["native_picker"] is True
    assert ui.post("/api/pick-folder", headers=WRITE).json() == {"path": str(tmp_path)}


def test_closing_window_stops_own_scan_only(home):
    """關閉視窗時：自己啟動的掃描要停下來並存檔，命令列啟動的不受影響。"""
    from cliptwin.ui.server import SOURCE, UiServer

    server = UiServer(home)
    server.start()
    con = connect(home)
    with jobs.Job(con, "命令列"):
        assert not server.scanning()

    def work():
        own = connect(home)
        with contextlib.suppress(jobs.Cancelled), jobs.Job(own, SOURCE) as job:
            for n in range(1000):
                job.update("測試", n, 1000)
                time.sleep(0.05)

    t = threading.Thread(target=work)
    t.start()
    while not server.scanning():
        time.sleep(0.02)
    server.stop()
    t.join(5)
    assert not t.is_alive() and jobs.current(con)["state"] == "stopped"


def test_login_token_is_not_in_browser_arguments(home, monkeypatch):
    """程序參數在 Linux 上所有帳號都看得到，所以代碼只能放在自己才能讀的檔案裡。"""
    from cliptwin.ui.server import UiServer

    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    server = UiServer(home)
    server.start()
    try:
        server.open_browser()
        token = parse_qs(urlparse(server.url).query)["t"][0]
        assert len(opened) == 1 and token not in opened[0]
        page = Path(url2pathname(urlparse(opened[0]).path))
        assert server.url in page.read_text(encoding="utf-8")
        if sys.platform != "win32":
            assert page.stat().st_mode & 0o077 == 0
        with httpx.Client(base_url=server.url.split("/?")[0]) as browser:
            r = browser.get(f"/?t={token}")
            # 不能用 3xx：從本機檔案跳過來時，SameSite=Strict 的 cookie 不會跟著重新導向送出
            assert r.status_code == 200 and 'url=/"' in r.text and token not in r.text
            assert browser.get("/api/state").status_code == 200
    finally:
        server.stop()
    assert not page.exists()
