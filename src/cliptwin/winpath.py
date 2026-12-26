"""把安裝資料夾加進使用者的 PATH（HKCU\\Environment）。

不在 NSIS 裡做：它的字串最長 1024 字，PATH 較長時會被截斷而弄壞。
"""

from __future__ import annotations


def edit(value: str, folder: str, add: bool) -> str:
    """回傳新的 PATH。其他項目的內容與順序不變；已經有（或本來就沒有）時原樣回傳。"""
    def same(item: str) -> bool:
        return item.strip().strip('"').rstrip("\\").lower() == folder.rstrip("\\").lower()

    items = value.split(";")
    if add:
        if any(same(i) for i in items):
            return value
        return f"{value.rstrip(';')};{folder}" if value.strip(";") else folder
    return ";".join(i for i in items if not same(i)) if any(same(i) for i in items) else value


def update(folder: str, add: bool) -> bool:
    """寫回登錄檔並通知其他程式；有改動時回傳 True。之後新開的終端機才會生效。"""
    import ctypes
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            old, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            old, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise SystemExit("使用者的 PATH 不是文字，沒有修改")
        new = edit(old, folder, add)
        if new == old:
            return False
        winreg.SetValueEx(key, "Path", 0, kind, new)  # 保留原本的型別，%VAR% 才會繼續展開
    # WM_SETTINGCHANGE 廣播，最多等 2 秒
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.c_wchar_p("Environment"), 2, 2000, None)
    return True
