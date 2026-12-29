"""本機圖形介面的後端。只綁 127.0.0.1；所有功能都呼叫和命令列相同的模組。

安全：啟動時產生一次性代碼，開啟頁面時換成 cookie；代碼不放進瀏覽器的程序參數；沒有 cookie 的請求一律拒絕，
並檢查 Host（擋 DNS rebinding）與寫入請求的自訂標頭（擋其他網站代發）。
圖片只能用資料庫裡的編號取得，網址不接受路徑。
"""

from __future__ import annotations

import os
import secrets
import socket
import string
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from collections.abc import Iterator
from pathlib import Path
from sqlite3 import Connection
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from cliptwin import __version__, jobs, report
from cliptwin.db import connect
from cliptwin.decode import DecodeError, preview
from cliptwin.scan import ScanAborted, check_root

STATIC = Path(__file__).parent / "static"
COOKIE = "cliptwin_session"
SOURCE = "圖形介面"
HEADER = "x-cliptwin"
INLINE = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "jpe": "image/jpeg", "jfif": "image/jpeg",
          "png": "image/png", "webp": "image/webp", "gif": "image/gif", "bmp": "image/bmp"}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; " \
      "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def _go_to(url: str) -> str:
    return f'<!DOCTYPE html><meta charset="utf-8"><title>ClipTwin</title><meta http-equiv="refresh" content="0;url={url}">'


class RunIn(BaseModel):
    folders: list[str] = []  # 空的表示清單裡全部
    allow_empty: bool = False


class FolderIn(BaseModel):
    path: str


class JudgeIn(BaseModel):
    duplicate: bool
    member: int | None = None


class PairIn(BaseModel):
    a: str
    b: str


def _db(request: Request) -> Iterator[Connection]:
    con = connect(request.app.state.data_dir)
    try:
        yield con
    finally:
        con.close()


Db = Annotated[Connection, Depends(_db)]


def create_app(data_dir: Path, hosts: set[str], token: str) -> FastAPI:
    app = FastAPI(title="ClipTwin", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.data_dir = data_dir
    app.state.pick_folder = None  # 桌面視窗會換成系統的資料夾對話框（window.py）
    session = secrets.token_urlsafe(32)
    unused = {token}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.headers.get("host") not in hosts:
            return Response("不允許的 Host", 421)
        given = request.query_params.get("t")
        if request.url.path == "/" and given:
            if given not in unused:
                return Response("連結已使用過，請從 ClipTwin 重新開啟。", 403, media_type="text/plain; charset=utf-8")
            unused.clear()
            # 不用 3xx：從 open_browser 的本機檔案跳過來時，SameSite=Strict 的 cookie 不會跟著重新導向送出
            r = HTMLResponse(_go_to("/"), headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
            r.set_cookie(COOKIE, session, httponly=True, samesite="strict")
            return r
        if not secrets.compare_digest(request.cookies.get(COOKIE, ""), session):
            return Response("請用 cliptwin app 開啟這個頁面。", 401, media_type="text/plain; charset=utf-8")
        if request.method not in ("GET", "HEAD") and request.headers.get(HEADER) != "1":
            return Response("缺少必要標頭", 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.get("/api/state")
    def state(con: Db) -> dict[str, Any]:
        return {"version": __version__, "job": jobs.current(con), "counts": report.counts(con),
                "folders": report.folders(con), "native_picker": app.state.pick_folder is not None}

    @app.post("/api/folders")
    def add_folder(body: FolderIn, con: Db) -> dict:
        path = Path(body.path.strip().strip('"')).expanduser()
        if not path.is_absolute():
            raise HTTPException(400, "請填完整路徑")
        try:
            path = check_root(con, path)
        except ScanAborted as exc:
            raise HTTPException(400, str(exc)) from None
        con.execute("INSERT INTO roots(path) VALUES (?) ON CONFLICT(path) DO NOTHING", (str(path),))
        con.commit()
        return {"path": str(path)}

    @app.post("/api/folders/remove")
    def remove_folder(body: FolderIn, con: Db) -> dict:
        _idle(con)
        if not report.remove_folder(con, body.path):
            raise HTTPException(404, "清單裡沒有這個資料夾")
        return {}

    @app.post("/api/pick-folder")
    def pick_folder() -> dict:
        """用系統的對話框選資料夾；取消時 path 是 null。只有桌面視窗有這個功能。"""
        if app.state.pick_folder is None:
            raise HTTPException(404, "這個開啟方式沒有系統對話框")
        return {"path": app.state.pick_folder()}

    @app.get("/api/browse")
    def browse(path: str = "") -> dict:
        """資料夾選擇器：只回傳子資料夾的名稱，不列檔案。"""
        if not path:
            home = Path.home()
            places = [{"name": "使用者資料夾", "path": str(home)}]
            if sys.platform == "win32":
                places += [{"name": f"{d}:", "path": f"{d}:\\"} for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
            else:
                places += [{"name": p, "path": p} for p in ("/", "/mnt", "/media", "/Volumes") if os.path.isdir(p)]
            return {"path": "", "parent": None, "folders": places}
        p = Path(path)
        if not p.is_absolute() or not p.is_dir():
            raise HTTPException(400, "找不到這個資料夾")
        try:
            with os.scandir(p) as it:
                names = sorted((e.name for e in it if e.is_dir() and not e.name.startswith((".", "$"))), key=str.lower)
        except OSError as exc:
            raise HTTPException(403, f"無法讀取：{exc.strerror or exc}") from None
        return {"path": str(p), "parent": str(p.parent) if p.parent != p else "",
                "folders": [{"name": n, "path": str(p / n)} for n in names]}

    @app.post("/api/run", status_code=202)
    def run(body: RunIn, con: Db) -> dict:
        _idle(con)
        targets = [Path(f) for f in body.folders] or [Path(f["path"]) for f in report.folders(con)]
        if not targets:
            raise HTTPException(400, "請先加入資料夾")
        try:
            jobs.Background(data_dir, SOURCE, targets, body.allow_empty)
        except jobs.JobBusy as exc:
            raise HTTPException(409, str(exc)) from None
        return {}

    @app.post("/api/stop")
    def stop(con: Db) -> dict:
        jobs.cancel(con)
        return {}

    @app.get("/api/groups")
    def groups(con: Db, status: str | None = Query(None, pattern="^(same|review)$"),
               limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)) -> dict:
        return {"groups": report.groups(con, status, limit, offset), "counts": report.counts(con)}

    @app.post("/api/groups/{gid}/judge")
    def judge(gid: str, body: JudgeIn, con: Db) -> dict:
        _idle(con)
        try:
            return {"recorded": report.judge_group(con, gid, body.duplicate, body.member)}
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from None

    @app.get("/api/judgments")
    def judgments(con: Db) -> list[dict]:
        return report.judgments(con)

    @app.post("/api/judgments/undo")
    def undo(body: PairIn, con: Db) -> dict:
        _idle(con)
        if not report.undo_judgment(con, body.a, body.b):
            raise HTTPException(404, "找不到這個判斷")
        return {}

    @app.get("/api/errors")
    def errors(con: Db) -> list[dict]:
        return report.errors(con)

    @app.get("/api/export")
    def export(con: Db, format: str = Query("csv", pattern="^(csv|json)$")) -> Response:
        rows = report.groups(con)
        if format == "json":
            body, kind = report.to_json(rows).encode(), "application/json"
        else:
            body, kind = report.to_csv(rows).encode("utf-8-sig"), "text/csv; charset=utf-8"
        return Response(body, media_type=kind,
                        headers={"Content-Disposition": f'attachment; filename="cliptwin.{format}"'})

    def _media(con: Connection, media_id: int) -> Path:
        r = con.execute("SELECT ro.path, m.rel_path FROM media m JOIN roots ro ON ro.id=m.root_id WHERE m.id=?",
                        (media_id,)).fetchone()
        if r is None:
            raise HTTPException(404, "找不到這個檔案")
        return Path(r["path"]) / r["rel_path"]

    @app.get("/thumb/{media_id}")
    def thumb(media_id: int, con: Db) -> Response:
        r = con.execute("SELECT f.thumb FROM media m JOIN features f USING (content_hash) WHERE m.id=?",
                        (media_id,)).fetchone()
        if r is None:
            raise HTTPException(404, "沒有縮圖")
        return Response(r["thumb"], media_type="image/jpeg")

    @app.get("/image/{media_id}")
    def image(media_id: int, con: Db) -> Response:
        path = _media(con, media_id)
        if not path.is_file():
            raise HTTPException(404, "檔案已不在原位置")
        kind = INLINE.get(path.suffix[1:].lower())
        if kind:
            return FileResponse(path, media_type=kind)
        try:  # 瀏覽器不會顯示的格式（TIFF、HEIC）轉成 JPEG 再給
            return Response(preview(path.read_bytes()), media_type="image/jpeg")
        except (OSError, DecodeError) as exc:
            raise HTTPException(422, f"無法顯示：{exc}") from None

    @app.post("/api/reveal/{media_id}")
    def reveal(media_id: int, con: Db) -> dict:
        """在檔案總管中顯示。只開啟資料夾，不執行檔案。"""
        path = _media(con, media_id)
        if not path.exists():
            raise HTTPException(404, "檔案已不在原位置")
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{path}"')  # explorer 要求這種寫法；檔名不可能含雙引號
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
        return {}

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def _idle(con: Connection) -> None:
    """掃描或比對進行中時不能改分組，否則會互相覆蓋。"""
    job = jobs.current(con)
    if job and job["state"] == "running":
        raise HTTPException(409, f"{job['source']}正在執行，完成後再試")


class UiServer:
    """在背景執行緒跑後端，讓瀏覽器版和桌面視窗版共用。"""

    def __init__(self, data_dir: Path, port: int = 0) -> None:
        import uvicorn

        connect(data_dir).close()
        self.data_dir = data_dir
        self._login_page: Path | None = None
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":  # Windows 的 SO_REUSEADDR 會讓兩個程式搶同一個埠
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise SystemExit(f"埠 {port} 已被使用，請換一個 --port，或不指定讓程式自動挑選（{exc.strerror}）") from None
        port = self._sock.getsockname()[1]
        token = secrets.token_urlsafe(24)
        self.url = f"http://127.0.0.1:{port}/?t={token}"
        self.app = create_app(data_dir, {f"127.0.0.1:{port}", f"localhost:{port}"}, token)
        # log_config=None：無主控台的執行檔沒有 stdout，uvicorn 預設的紀錄設定會出錯
        self._server = uvicorn.Server(uvicorn.Config(self.app, log_level="warning", log_config=None))
        self._thread = threading.Thread(target=self._server.run, kwargs={"sockets": [self._sock]},
                                        name="cliptwin-ui", daemon=True)

    def start(self, timeout: float = 20) -> None:
        self._thread.start()
        deadline = time.monotonic() + timeout
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("ClipTwin 的本機服務無法啟動")
            time.sleep(0.02)

    def open_browser(self) -> None:
        """開瀏覽器並登入。程序參數在 Linux 上所有帳號都看得到，所以只傳檔案路徑，
        登入網址寫在只有自己能讀的檔案裡（mkstemp 的權限是 0600）。"""
        fd, name = tempfile.mkstemp(prefix="cliptwin-", suffix=".html")
        self._login_page = Path(name)
        with open(fd, "w", encoding="utf-8") as f:
            f.write(_go_to(self.url))
        webbrowser.open(self._login_page.as_uri())

    def scanning(self) -> bool:
        """這個視窗啟動的掃描還在跑嗎（命令列啟動的不受關閉視窗影響，不算）。"""
        con = connect(self.data_dir)
        try:
            job = jobs.current(con)
            return bool(job and job["state"] == "running" and job["source"] == SOURCE)
        finally:
            con.close()

    def stop(self, timeout: float = 15) -> None:
        """先讓掃描存檔停下來再結束，否則下次開啟要等一分鐘才會當它已中斷。"""
        if self.scanning():
            con = connect(self.data_dir)
            try:
                jobs.cancel(con)
            finally:
                con.close()
            deadline = time.monotonic() + timeout
            while self.scanning() and time.monotonic() < deadline:
                time.sleep(0.1)
        self._server.should_exit = True
        self._thread.join(timeout=5)
        if self._login_page:
            self._login_page.unlink(missing_ok=True)


def serve(data_dir: Path, port: int = 0, open_browser: bool = True) -> None:
    """用瀏覽器開啟；在終端機按 Ctrl+C 結束。"""
    server = UiServer(data_dir, port)
    server.start()
    print(f"ClipTwin 已開啟；瀏覽器沒有自動登入時，請開啟這個網址：\n{server.url}\n按 Ctrl+C 結束。", flush=True)
    if open_browser:
        server.open_browser()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
