"""命令列。所有指令都只讀被掃描的資料夾；結果存在自己的資料目錄。"""

from __future__ import annotations

import os
import platform
import sqlite3
import sys
from pathlib import Path
from typing import Annotated

import typer
from platformdirs import user_data_dir

from cliptwin import __version__, report
from cliptwin.db import connect

app = typer.Typer(help="找出重複或改過的圖片與影片。只列出結果，不會動你的檔案。", no_args_is_help=True)
testset_app = typer.Typer(help="產生測試資料，量找回率與誤配率。", no_args_is_help=True)
app.add_typer(testset_app, name="testset")

DataDir = Annotated[Path | None, typer.Option("--data-dir", envvar="CLIPTWIN_HOME", help="資料庫位置")]


def _data_dir(value: Path | None) -> Path:
    return value or Path(user_data_dir("ClipTwin", appauthor=False))


def _size(n: int) -> str:
    v = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if v < 1024:
            return f"{v:.0f} {unit}" if unit == "B" else f"{v:.1f} {unit}"
        v /= 1024
    return f"{v:.1f} TB"


Workers = Annotated[int | None, typer.Option(min=1, max=32, help="同時處理幾個檔案；預設依 CPU 決定")]
AllowEmpty = Annotated[bool, typer.Option("--allow-empty", help="資料夾真的清空了")]


def _bar(phase: str, done: int, total: int) -> None:
    if sys.stderr.isatty():
        typer.echo(f"\r\033[K  {phase} {done}／{total}" if total else f"\r\033[K  {phase}", nl=False, err=True)


def _bar_end() -> None:
    if sys.stderr.isatty():
        typer.echo("\r\033[K", nl=False, err=True)


def _run(data_dir: Path | None, folders: list[Path] | None, do_scan: bool, do_match: bool,
         workers: int | None = None, allow_empty: bool = False) -> None:
    from cliptwin import jobs

    home = _data_dir(data_dir)
    con = connect(home)
    bad = []
    try:
        with jobs.Job(con, "命令列", _bar) as job:
            if do_scan:
                targets = folders or [Path(r[0]) for r in con.execute("SELECT path FROM roots ORDER BY id")]
                if not targets:
                    typer.echo("還沒有資料夾。請指定要掃描的資料夾，例如 cliptwin run D:\\Photos", err=True)
                    raise typer.Exit(2)
                ok, bad = jobs.run_scans(con, home, targets, job, workers, allow_empty)
                _bar_end()
                for folder, r in ok:
                    typer.echo(f"{folder}\n  {jobs.describe_scan(r)}")
                for folder, why in bad:
                    typer.echo(f"{folder}\n  已停止：{why}", err=True)
            if do_match:
                r = jobs.run_match(con, job)
                _bar_end()
                typer.echo(f"比對完成：{jobs.describe_match(r)}")
    except jobs.JobBusy as exc:
        typer.echo(f"{exc}。請等它結束，或在 UI 按停止。", err=True)
        raise typer.Exit(3) from None
    except jobs.Cancelled as exc:
        _bar_end()
        typer.echo(f"{exc}，已完成的部分已存檔。", err=True)
        raise typer.Exit(130) from None
    if bad:
        raise typer.Exit(1)


def _stage(value: int) -> int:
    if value != 1:
        raise typer.BadParameter(f"第 {value} 階段還沒實作，目前只有第一階段（圖片）")
    return value


Stage = Annotated[int, typer.Option(callback=_stage, help="1 圖片；2 影片；3 角落廣告；4 廣告片段")]


@app.command()
def run(folders: Annotated[list[Path] | None, typer.Argument(help="不給就用之前掃過的資料夾")] = None,
        data_dir: DataDir = None, workers: Workers = None, allow_empty: AllowEmpty = False) -> None:
    """掃描加比對，一次做完。適合放進工作排程器。"""
    _run(data_dir, folders, True, True, workers, allow_empty)


@app.command()
def scan(folders: Annotated[list[Path] | None, typer.Argument(help="不給就用之前掃過的資料夾")] = None,
         data_dir: DataDir = None, workers: Workers = None, allow_empty: AllowEmpty = False) -> None:
    """只建立圖片特徵。只處理新增或改過的檔案，中斷後重跑會接著做。"""
    _run(data_dir, folders, True, False, workers, allow_empty)


@app.command()
def match(stage: Stage = 1, data_dir: DataDir = None) -> None:
    """只比對並分組，不必重新掃描。"""
    _run(data_dir, None, False, True)


@app.command()
def folders(remove: Annotated[Path | None, typer.Option(help="從清單移除，不會動到裡面的檔案")] = None,
            data_dir: DataDir = None) -> None:
    """列出掃描過的資料夾。"""
    con = connect(_data_dir(data_dir))
    if remove:
        if not report.remove_folder(con, str(remove.resolve())):
            typer.echo(f"清單裡沒有 {remove}", err=True)
            raise typer.Exit(1)
        typer.echo(f"已從清單移除 {remove}，裡面的檔案沒有變動。")
    for f in report.folders(con):
        typer.echo(f"{f['path']}\n  圖片 {f['images']} 張，上次掃描 {f['last_scan'] or '未完成'}")


@app.command()
def judge(group_id: str, answer: Annotated[str, typer.Argument(help="yes 是重複；no 不是重複")],
          file: Annotated[int | None, typer.Option(help="只針對組內第幾個檔案（show 顯示的編號）")] = None,
          data_dir: DataDir = None) -> None:
    """標記一組是不是重複。和 UI 的按鈕作用相同，重新掃描後仍會保留。"""
    if answer not in ("yes", "no"):
        raise typer.BadParameter("只能是 yes 或 no")
    try:
        n = report.judge_group(connect(_data_dir(data_dir)), group_id, answer == "yes", None if file is None else file - 1)
    except LookupError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    typer.echo(f"已記錄 {n} 個判斷。")


@app.command("list")
def list_groups(status: Annotated[str | None, typer.Option(help="same 重複；review 待確認")] = None,
                limit: Annotated[int, typer.Option(min=1)] = 20, data_dir: DataDir = None) -> None:
    """列出群組，可省下空間最多的在前面。"""
    con = connect(_data_dir(data_dir))
    rows = report.groups(con, status, limit)
    if not rows:
        typer.echo("沒有結果。先執行 cliptwin run 資料夾。")
        return
    for g in rows:
        typer.echo(f"\n[{g['id']}] {report.STATUS_TEXT[g['status']]}，其他版本共 {_size(g['extra_bytes'])}")
        for m in g["members"]:
            typer.echo(f"  {'保留' if m['keep'] else '　　'} {m['width']}×{m['height']} {_size(m['size']):>9}  "
                       f"{report.full_path(m)}（{m['reason']}）")
    c = report.counts(con)
    typer.echo(f"\n共 {c['same']} 組重複、{c['review']} 組待確認，這裡列出 {len(rows)} 組。")


@app.command()
def show(group_id: str, data_dir: DataDir = None) -> None:
    """看一組的比對依據。"""
    g = report.group(connect(_data_dir(data_dir)), group_id)
    if g is None:
        typer.echo(f"找不到群組 {group_id}", err=True)
        raise typer.Exit(1)
    typer.echo(f"[{g['id']}] {report.STATUS_TEXT[g['status']]}")
    for n, m in enumerate(g["members"], 1):
        typer.echo(f"\n{n}. {'保留 ' if m['keep'] else ''}{report.full_path(m)}\n  {m['width']}×{m['height']} {m['format']} "
                   f"{_size(m['size'])}，{m['reason']}")
        if e := m["evidence"]:
            typer.echo(f"  雜湊差 {e['distance']}／256，位移 {e['flow'] / 10:.2f}%，最大局部差異 {e['worst'] * 100:.0f}%，"
                       f"比對尺寸 {e['side']}")


@app.command()
def export(output: Annotated[Path | None, typer.Option("--output", "-o", help="不給就印到螢幕")] = None,
           fmt: Annotated[str, typer.Option("--format", help="json 或 csv")] = "json",
           status: Annotated[str | None, typer.Option(help="same 或 review")] = None, data_dir: DataDir = None) -> None:
    """匯出全部群組。"""
    if fmt not in ("json", "csv"):
        typer.echo("格式只能是 json 或 csv", err=True)
        raise typer.Exit(2)
    rows = report.groups(connect(_data_dir(data_dir)), status)
    text = report.to_json(rows) if fmt == "json" else report.to_csv(rows)
    if output is None:
        typer.echo(text)
    else:  # utf-8-sig：Excel 才不會把中文顯示成亂碼
        output.write_text(text, encoding="utf-8-sig" if fmt == "csv" else "utf-8", newline="")
        typer.echo(f"已匯出 {len(rows)} 組到 {output}")


@app.command("app")
def app_command(browser: Annotated[bool, typer.Option("--browser", help="用瀏覽器開，不用桌面視窗")] = False,
                port: Annotated[int, typer.Option(min=0, max=65535, help="0 表示自動挑選")] = 0,
                open_browser: Annotated[bool, typer.Option("--open/--no-open", help="要不要自動打開；--no-open 只顯示網址")] = True,
                data_dir: DataDir = None) -> None:
    """開啟圖形介面。只有這台電腦連得到。"""
    from cliptwin.ui import window
    from cliptwin.ui.server import serve

    home = _data_dir(data_dir)
    if open_browser and not browser and window.available() is None:
        window.run(home, port)
    else:
        serve(home, port, open_browser)


@app.command("mcp")
def mcp_command(allow_judge: Annotated[bool, typer.Option("--allow-judge", help="也讓 AI 標記是不是重複；預設只能查詢和掃描")] = False,
                config: Annotated[bool, typer.Option("--config", help="顯示接到 AI 程式的設定後結束")] = False,
                data_dir: DataDir = None) -> None:
    """給 AI 程式（例如 Claude Code）用的 MCP 伺服器，由 AI 程式自己啟動。"""
    from cliptwin import mcp_server

    if config:
        typer.echo(mcp_server.client_config(allow_judge, data_dir))
    else:
        mcp_server.serve(_data_dir(data_dir), allow_judge)


@app.command("path", hidden=True)
def path_command(action: Annotated[str, typer.Argument(help="add 或 remove")]) -> None:
    """安裝程式用：把這個執行檔的資料夾加進／移出使用者的 PATH。"""
    from cliptwin import winpath

    if sys.platform != "win32" or not getattr(sys, "frozen", False) or action not in ("add", "remove"):
        typer.echo("只給 Windows 安裝程式使用", err=True)
        raise typer.Exit(2)
    winpath.update(str(Path(sys.executable).parent), add=action == "add")


@app.command()
def doctor(data_dir: DataDir = None) -> None:
    """檢查環境與資料庫。"""
    import shutil

    import numpy
    import PIL

    from cliptwin.decode import HEIC_OK

    home = _data_dir(data_dir)
    typer.echo(f"ClipTwin {__version__}，Python {platform.python_version()}，{platform.system()} {platform.machine()}")
    typer.echo(f"Pillow {PIL.__version__}，NumPy {numpy.__version__}，SQLite {sqlite3.sqlite_version}")
    typer.echo(f"HEIC：{'支援' if HEIC_OK else '未安裝（選用）'}")
    typer.echo(f"ffmpeg：{shutil.which('ffmpeg') or '找不到（第二階段才需要）'}")
    con = connect(home)
    ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    c = report.counts(con)
    typer.echo(f"資料庫：{home / 'cliptwin.db'}，{'正常' if ok else '損壞'}")
    typer.echo(f"圖片 {c['images']} 張，重複 {c['same']} 組，待確認 {c['review']} 組，讀取失敗 {c['errors']} 個")
    for r in con.execute("SELECT ro.path, e.rel_path, e.message FROM job_errors e JOIN roots ro ON ro.id=e.root_id LIMIT 10"):
        typer.echo(f"  失敗：{Path(r['path']) / r['rel_path']}：{r['message']}")
    if not ok:
        raise typer.Exit(1)


@testset_app.command("make")
def testset_make(sources: Annotated[Path, typer.Argument(help="放原圖的資料夾，每張都要是不同的圖")],
                 output: Annotated[Path, typer.Argument(help="測試資料要放哪裡（空資料夾或不存在）")],
                 bursts: Annotated[Path | None, typer.Option(help="連拍照片的資料夾，每個子資料夾是一組")] = None,
                 limit: Annotated[int, typer.Option(min=2)] = 200) -> None:
    """用你的原圖產生各種尺寸與品質的版本，另外產生模擬連拍。原圖只讀取，不會改動。"""
    from cliptwin.testset import TestsetError, make

    try:
        n = make(sources, output, bursts, limit)
    except TestsetError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    typer.echo(f"已產生 {n['files']} 個檔案：原圖 {n['sources']} 張、連拍 {n['bursts']} 組，放在 {output}")


@testset_app.command("eval")
def testset_eval(testset: Annotated[Path, typer.Argument(help="testset make 產生的資料夾")],
                 output: Annotated[Path | None, typer.Option("--output", "-o", help="把報告存成 Markdown")] = None) -> None:
    """掃描並比對測試資料，算出找回率與誤配率。使用暫時的資料庫。"""
    from cliptwin.testset import evaluate, to_markdown

    r = evaluate(testset)
    text = to_markdown(r)
    typer.echo(text)
    if output:
        output.write_text(text, encoding="utf-8")
    if not r["passed"]:
        raise typer.Exit(1)
