"""桌面視窗：用系統內建的瀏覽器元件（Windows 是 WebView2）顯示和瀏覽器版相同的頁面。

套件是 optional extra `window`，Windows 安裝版已包含。視窗打不開時改用瀏覽器，不會整個不能用。
"""

from __future__ import annotations

import hashlib
import logging
import sys
from pathlib import Path

from cliptwin.ui.server import UiServer

TITLE = "ClipTwin"
ICON = Path(__file__).with_name("cliptwin.ico")
CLOSING = "掃描還在進行。\n\n現在關閉會停止掃描，已完成的部分會保留，下次接著做。要關閉嗎？"
log = logging.getLogger(__name__)
_mutex = None  # 行程結束前要一直持有


def available() -> str | None:
    """可以開桌面視窗時回傳 None，否則回傳原因。"""
    if sys.platform not in ("win32", "darwin"):
        return "這個系統沒有桌面視窗，改用瀏覽器"
    try:
        import webview  # noqa: F401
    except ImportError:
        return "沒有安裝桌面視窗套件"
    if sys.platform == "win32":
        try:
            from webview.platforms import winforms
        except Exception as exc:  # noqa: BLE001 — .NET 載入失敗的例外種類很多，一律改用瀏覽器
            log.warning("無法載入桌面視窗：%s", exc)
            return "無法載入 .NET 元件"
        if winforms.renderer != "edgechromium":  # 沒有 WebView2 時會退回 IE 核心，畫面無法使用
            return "這台電腦沒有 Microsoft Edge WebView2"
    return None


def run(data_dir: Path, port: int = 0) -> None:
    """開視窗並等到關閉。同一份資料已經開著時，改把那個視窗帶到最前面。"""
    if already_open(data_dir):
        focus_existing()
        return
    _open(data_dir, port)


def _open(data_dir: Path, port: int = 0) -> None:
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True  # 預設會默默取消下載，匯出就沒有反應
    server = UiServer(data_dir, port)
    server.start()
    try:
        window = webview.create_window(TITLE, server.url, width=1200, height=840, min_size=(720, 560))

        def pick_folder() -> str | None:
            chosen = window.create_file_dialog(webview.FileDialog.FOLDER)
            return chosen[0] if chosen else None

        server.app.state.pick_folder = pick_folder
        window.events.closing += lambda: not server.scanning() or confirm(CLOSING)
        webview.start(icon=str(ICON))
    finally:
        server.stop()


# ---- Windows ----
def already_open(data_dir: Path) -> bool:
    """用具名 mutex 判斷。啟動要幾秒，使用者常會多點一次。"""
    global _mutex
    if sys.platform != "win32":
        return False
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    key = hashlib.sha256(str(data_dir.resolve()).lower().encode()).hexdigest()[:16]
    _mutex = kernel32.CreateMutexW(None, False, f"ClipTwin-{key}")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def focus_existing() -> None:
    """把已經開著的視窗帶到最前面。也比對視窗類別，避免找到同名的檔案總管視窗。"""
    import ctypes

    user32 = ctypes.windll.user32
    user32.FindWindowExW.restype = ctypes.c_void_p
    user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    hwnd = None
    while hwnd := user32.FindWindowExW(None, hwnd, None, TITLE):
        name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(ctypes.c_void_p(hwnd), name, 256)
        if name.value.startswith("WindowsForms"):
            if user32.IsIconic(ctypes.c_void_p(hwnd)):
                user32.ShowWindow(ctypes.c_void_p(hwnd), 9)  # SW_RESTORE
            user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            return


def _message(text: str, flags: int) -> int:
    import ctypes

    user32 = ctypes.windll.user32
    user32.GetActiveWindow.restype = ctypes.c_void_p
    # MB_SETFOREGROUND：沒有主視窗時（改用瀏覽器）訊息框才不會被蓋住
    return user32.MessageBoxW(ctypes.c_void_p(user32.GetActiveWindow()), text, TITLE, flags | 0x10000)


def confirm(text: str) -> bool:
    if sys.platform != "win32":
        return True
    return _message(text, 0x04 | 0x30 | 0x100) == 6  # 是／否、警告圖示、預設選「否」


def error(text: str) -> None:
    if sys.platform == "win32":
        _message(text, 0x10)


def run_without_window(data_dir: Path, reason: str) -> None:
    """雙擊啟動但開不了視窗：改用瀏覽器。沒有主控台可以按 Ctrl+C，所以用訊息框當結束按鈕。"""
    import webbrowser

    server = UiServer(data_dir)
    server.start()
    try:
        webbrowser.open(server.url)
        _message(f"{reason}，已改用瀏覽器開啟 ClipTwin。\n\n用完後按「確定」結束 ClipTwin。", 0x40)
    finally:
        server.stop()


def main(data_dir: Path) -> None:
    """ClipTwinApp.exe 的進入點：沒有主控台，訊息寫到資料目錄的 app.log，錯誤用訊息框顯示。"""
    data_dir.mkdir(parents=True, exist_ok=True)
    if already_open(data_dir):
        focus_existing()
        return
    sys.stdout = sys.stderr = open(data_dir / "app.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    try:
        reason = available()
        if reason is None:
            _open(data_dir)
        else:
            run_without_window(data_dir, reason)
    except BaseException as exc:
        log.exception("ClipTwin 無法執行")
        error(f"ClipTwin 無法執行：{exc}\n\n詳細紀錄：{data_dir / 'app.log'}")
        raise SystemExit(1) from None
