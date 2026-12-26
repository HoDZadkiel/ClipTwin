"""打包 Windows 版：PyInstaller 產生程式資料夾，再用 NSIS 包成安裝程式。

在 Windows 上（需要 NSIS 3，makensis 要在 PATH 或預設安裝位置）：
    uv sync --no-dev --group build --extra window
    uv run --no-sync python src/scripts/build_windows.py

在 Linux 上用 Wine 打包見 docs/packaging.md。產出放在 dist/（不進版控）。
"""

from __future__ import annotations

import argparse
import importlib.metadata as md
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ROOT / "deploy" / "windows"
APP = "ClipTwin"
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "src/cliptwin/__init__.py").read_text(encoding="utf-8"))[1]
LICENSE_FILE = re.compile(r"(licen[sc]e|copying|notice)", re.IGNORECASE)
VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040404B0', [StringStruct('CompanyName', 'HoDZadkiel'),
    StringStruct('FileDescription', {desc!r}), StringStruct('FileVersion', {version!r}), StringStruct('ProductName', 'ClipTwin'),
    StringStruct('ProductVersion', {version!r}), StringStruct('OriginalFilename', {file!r})])]),
    VarFileInfo([VarStruct('Translation', [0x0404, 1200])])])
"""


def numeric() -> str:
    return ".".join((re.findall(r"\d+", VERSION) + ["0"] * 4)[:4])


def package_license(dist: md.Distribution) -> str:
    meta = dist.metadata
    names = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    name = meta.get("License-Expression") or "、".join(names) or (meta.get("License") or "").split("\n")[0]
    texts = [Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace").strip()
             for f in dist.files or [] if LICENSE_FILE.match(f.name) and f.suffix not in (".py", ".pyc")]
    if not name and not texts:
        raise SystemExit(f"套件 {meta['Name']} 沒有授權資訊，請查明後補上")
    return "\n\n".join([f"#### {meta['Name']} {dist.version}（{name or '見原文'}）", *(texts or ["（套件沒有附授權原文）"])])


def third_party_licenses() -> str:
    """打包環境裡所有套件的授權，寧可多列；ClipTwin 本身不在內。"""
    dists = {d.metadata["Name"].lower(): d for d in md.distributions()}
    for own in ("cliptwin", "pip"):
        dists.pop(own, None)
    python = next(p for p in (Path(sys.base_prefix) / "LICENSE.txt", Path(sys.base_prefix) / "Lib/LICENSE.txt") if p.is_file())
    return "\n\n".join([
        "ClipTwin 包含的第三方軟體與授權",
        "SQLite：Public domain，https://www.sqlite.org/copyright.html\n"
        "Microsoft Visual C++ Runtime：Microsoft 可轉散布元件，https://visualstudio.microsoft.com/license-terms/",
        f"#### Python {platform.python_version()}", python.read_text(encoding="utf-8", errors="replace").strip(),
        *(package_license(dists[n]) for n in sorted(dists)),
        *(f"#### {p.stem}\n\n{p.read_text(encoding='utf-8').strip()}" for p in sorted((WINDOWS / "licenses").glob("*.txt"))),
    ]) + "\n"


def build(out: Path) -> None:
    work = out / "build"
    shutil.rmtree(out / APP, ignore_errors=True)
    (work / "cliptwin").mkdir(parents=True, exist_ok=True)
    nums = tuple(int(n) for n in numeric().split("."))
    for name, desc in (("ClipTwinApp", "ClipTwin"), ("cliptwin", "ClipTwin 命令列")):
        (work / "cliptwin" / f"{name}.txt").write_text(
            VERSION_INFO.format(nums=nums, desc=desc, version=VERSION, file=f"{name}.exe"), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(out), "--workpath", str(work),
                    str(WINDOWS / "cliptwin.spec")], check=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    (out / APP / "THIRD-PARTY-LICENSES.txt").write_text(third_party_licenses(), encoding="utf-8-sig")


def installer(out: Path) -> Path:
    places = [Path(os.environ[v]) / "NSIS/makensis.exe" for v in ("ProgramFiles(x86)", "ProgramFiles") if v in os.environ]
    makensis = shutil.which("makensis") or next((str(p) for p in places if p.is_file()), None)
    if makensis is None:
        raise SystemExit("找不到 NSIS 的 makensis。程式資料夾已在 dist/ClipTwin；裝好 NSIS 後加 --installer-only 重跑。")
    target = out / f"ClipTwin-{VERSION}-windows-x64-setup.exe"
    size_kb = sum(f.stat().st_size for f in (out / APP).rglob("*") if f.is_file()) // 1024
    subprocess.run([makensis, "-V2", "-INPUTCHARSET", "UTF8", f"-DVERSION={VERSION}", f"-DNUMERIC={numeric()}",
                    f"-DSOURCE={out / APP}", f"-DOUTPUT={target}", f"-DSIZE_KB={size_kb}", str(WINDOWS / "installer.nsi")], check=True)
    return target


def main() -> None:
    sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    only = ap.add_mutually_exclusive_group()
    only.add_argument("--app-only", action="store_true", help="只產生程式資料夾")
    only.add_argument("--installer-only", action="store_true", help="沿用已有的程式資料夾，只做安裝程式")
    args = ap.parse_args()
    out = args.out.resolve()
    if not args.installer_only:
        if sys.platform != "win32":
            raise SystemExit("程式資料夾要用 Windows 版 Python 產生；在 Linux 上請看 docs/packaging.md")
        build(out)
    if not args.app_only:
        path = installer(out)
        print(f"{path}（{path.stat().st_size / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
