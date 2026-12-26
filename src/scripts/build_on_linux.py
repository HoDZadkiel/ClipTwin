"""在 Linux 上用 Wine 產生 Windows 安裝程式，不需要 Windows 電腦或 GitHub Actions。

需要（Ubuntu 24.04）：
    dpkg --add-architecture i386 && apt-get update
    apt-get install --no-install-recommends wine wine64 wine32:i386 nsis gcc-mingw-w64-x86-64-win32
    以及 uv
執行：python3 src/scripts/build_on_linux.py [--work 暫存資料夾]

Python 與套件都是官方的 Windows 版，Wine 只負責執行 PyInstaller。Wine 9 缺少 numpy 要的幾個函式，
所以打包期間給 numpy 換上墊片（deploy/windows/wine-shim.c），完成後換回原檔，
並逐一比對發行檔裡的 DLL／PYD 和來源相同，才做安裝程式。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = "cpython-3.12-windows-x86_64-none"
CRT, SHIM = b"api-ms-win-crt-math-l1-1-0.dll", b"cliptwin-testshim-math-l11.dll"  # 長度必須相同


def sh(*args: object, **kw) -> None:
    subprocess.run([str(a) for a in args], check=True, **kw)


def natives(folder: Path) -> list[Path]:
    return [f for f in folder.rglob("*") if f.suffix.lower() in (".dll", ".pyd")]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def patch(folder: Path) -> None:
    """把 numpy 匯入的 DLL 名稱換成墊片。"""
    for f in natives(folder):
        data = f.read_bytes()
        if CRT in data:
            f.write_bytes(data.replace(CRT, SHIM))


class Wine:
    def __init__(self, prefix: Path) -> None:
        self.prefix = prefix
        # 只給必要的環境變數：外面的某些變數會讓 Wine 啟動失敗
        self.env = {"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"], "LANG": "C.UTF-8", "WINEDEBUG": "-all",
                    "WINEPREFIX": str(prefix), "DISPLAY": os.environ.get("DISPLAY", "")}

    def __call__(self, *args: object) -> None:
        # stdout 接管線：Windows 版 Python 在 Wine 裡接檔案或 /dev/null 時無法啟動
        p = subprocess.Popen(["wine", *map(str, args)], env=self.env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        lines = [line for line in p.stdout if "ld.so" not in line]
        if p.wait():
            raise SystemExit("".join(lines[-40:]) + f"\nWine 內的指令失敗：{args}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, default=ROOT / "build" / "wine")
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    args = ap.parse_args()
    work, out = args.work.resolve(), args.out.resolve()
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)

    sh("uv", "python", "install", "--install-dir", work / "python", PYTHON)
    py = next(p for p in (work / "python").glob("cpython-3.12.*-windows-*") if p.is_dir())
    site = py / "Lib" / "site-packages"
    sh("uv", "export", "--frozen", "--no-dev", "--group", "build", "--extra", "window", "--no-emit-project",
       "-o", work / "requirements.txt", cwd=ROOT, stdout=subprocess.DEVNULL)
    sh("uv", "pip", "install", "--python-platform", "x86_64-pc-windows-msvc", "--python-version", "3.12", "--require-hashes",
       "--only-binary", ":all:", "--no-binary", "proxy-tools", "--target", site, "-r", work / "requirements.txt")
    known = {digest(f) for f in natives(py)}
    shutil.copytree(site / "numpy", work / "numpy")

    wine = Wine(work / "prefix")
    wine("wineboot", "-i")
    windows = ROOT / "deploy" / "windows"
    sh("x86_64-w64-mingw32-gcc", "-shared", "-O2", "-fno-builtin", "-static", "-o",
       work / "prefix/drive_c/windows/system32" / SHIM.decode(), windows / "wine-shim.c", windows / "wine-shim.def", "-lm")
    patch(site / "numpy")
    wine(py / "python.exe", "-X", "utf8", ROOT / "src/scripts/build_windows.py", "--app-only", "--out", out)

    app = out / "ClipTwin"
    for f in natives(app / "_internal" / "numpy"):
        shutil.copy2(work / "numpy" / f.relative_to(app / "_internal" / "numpy"), f)
    if unknown := [str(f) for f in natives(app) if digest(f) not in known]:
        raise SystemExit(f"發行檔裡有來源不明的檔案，不做安裝程式：{unknown}")
    print(f"已核對 {len(natives(app))} 個 DLL／PYD 和來源相同")
    sh(sys.executable, ROOT / "src/scripts/build_windows.py", "--installer-only", "--out", out)


if __name__ == "__main__":
    main()
