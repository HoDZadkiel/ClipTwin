# PyInstaller onedir，由 src/scripts/build_windows.py 呼叫。兩個執行檔共用 _internal/：
#   ClipTwinApp.exe  雙擊開啟的桌面視窗，沒有主控台
#   cliptwin.exe     命令列
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

HERE = Path(SPECPATH)  # noqa: F821
ROOT = HERE.parents[1]

a = Analysis(  # noqa: F821
    [str(HERE / "entry.py")],
    pathex=[str(ROOT / "src")],
    datas=collect_data_files("cliptwin", excludes=["**/__pycache__"]) + copy_metadata("pythonnet") + copy_metadata("clr_loader"),
    hiddenimports=collect_submodules("cliptwin") + collect_submodules("uvicorn") + ["webview.platforms.winforms", "mcp.server.stdio"],
    excludes=["tkinter", "setuptools", "pytest", "httpx", "pillow_heif"],  # pillow-heif 的 wheel 內含 GPL 的 x265，不能放進發行檔
)
pyz = PYZ(a.pure)  # noqa: F821
OPTIONS = [("X utf8=1", None, "OPTION")]  # 輸出導向檔案時一律 UTF-8，英文版 Windows 才不會出錯


def exe(name, console):
    return EXE(  # noqa: F821
        pyz, a.scripts, OPTIONS, exclude_binaries=True, name=name, console=console, upx=False,  # UPX 容易被防毒誤判
        icon=str(ROOT / "src" / "cliptwin" / "ui" / "cliptwin.ico"), version=str(Path(workpath) / f"{name}.txt"),  # noqa: F821
    )


COLLECT(exe("ClipTwinApp", False), exe("cliptwin", True), a.binaries, a.datas, name="ClipTwin", upx=False)  # noqa: F821
