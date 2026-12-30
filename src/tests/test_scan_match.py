from __future__ import annotations

import os
import shutil

import pytest
from PIL import Image

from cliptwin import jobs, report
from cliptwin.db import connect
from cliptwin.match import match_images
from cliptwin.scan import ScanAborted, scan
from tests.conftest import names, picture, screen


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): (p.stat().st_mtime_ns, p.read_bytes()) for p in folder.rglob("*") if p.is_file()}


def add(folder, name, seed, scale=1.0, **kw):
    im = picture(seed)
    if scale != 1:
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.LANCZOS)
    p = folder / name
    p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p, **kw)
    return p


def test_finds_resolutions_and_suggests_largest(con, pics, home):
    add(pics, "a.png", 1)
    add(pics, "小/a_half.jpg", 1, 0.5)
    add(pics, "a_third.webp", 1, 0.35)
    add(pics, "b.png", 2)
    before = snapshot(pics)
    scan(con, pics, home)
    match_images(con)
    assert names(con) == [["a.png", "a_third.webp", "小/a_half.jpg"]]
    g = report.groups(con)[0]
    assert [m["rel_path"] for m in g["members"] if m["keep"]] == ["a.png"]
    assert snapshot(pics) == before  # 對來源只讀


def test_rescan_is_incremental_and_follows_moves(con, pics, home):
    add(pics, "a.png", 1)
    add(pics, "b.png", 2)
    assert scan(con, pics, home).extracted == 2
    r = scan(con, pics, home)
    assert (r.unchanged, r.extracted) == (2, 0)
    os.rename(pics / "a.png", pics / "改名.png")
    r = scan(con, pics, home)
    assert (r.reused, r.extracted, r.missing) == (1, 0, 1)
    add(pics, "b.png", 3)
    assert scan(con, pics, home).extracted == 1


def test_exact_copies_and_flat_images(con, pics, home):
    p = add(pics, "a.png", 1)
    shutil.copy(p, pics / "copy.png")
    Image.new("RGB", (400, 300), "white").save(pics / "white.png")
    Image.new("RGB", (400, 300), "black").save(pics / "black.png")
    scan(con, pics, home)
    match_images(con)
    assert names(con) == [["a.png", "copy.png"]]
    assert report.groups(con)[0]["exact_only"]


def test_unmounted_folder_keeps_data(con, pics, home):
    add(pics, "a.png", 1)
    scan(con, pics, home)
    (pics / "a.png").unlink()
    with pytest.raises(ScanAborted):
        scan(con, pics, home)
    assert con.execute("SELECT COUNT(*) FROM media WHERE missing=0").fetchone()[0] == 1
    assert scan(con, pics, home, allow_empty=True).missing == 1
    pics.rmdir()
    with pytest.raises(ScanAborted):
        scan(con, pics, home)


def test_nested_folders_are_rejected(con, pics, home):
    add(pics, "sub/a.png", 1)
    scan(con, pics, home)
    with pytest.raises(ScanAborted, match="已經包含"):
        scan(con, pics / "sub", home)
    with pytest.raises(ScanAborted, match="先從清單移除"):
        scan(con, pics.parent, home)


def test_broken_file_is_recorded_once(con, pics, home, monkeypatch):
    (pics / "bad.jpg").write_bytes(b"nope")
    add(pics, "a.png", 1)
    assert scan(con, pics, home).failed == 1
    calls = []
    monkeypatch.setattr("cliptwin.scan.decode_image", lambda d: calls.append(d))
    assert scan(con, pics, home).failed == 1 and not calls  # 沒變就不重試
    monkeypatch.undo()
    add(pics, "bad.jpg", 2)
    assert scan(con, pics, home).failed == 0
    assert report.errors(con) == []


def test_disconnect_during_scan_stops_and_resumes(con, pics, home, monkeypatch):
    for i in range(30):
        add(pics, f"{i:02d}.png", i, 0.3)
    import builtins
    real, count = builtins.open, [0]

    def flaky(path, *a, **k):
        if str(path).startswith(str(pics)):
            count[0] += 1
            if count[0] > 8:
                raise OSError("網路名稱已不存在")
        return real(path, *a, **k)

    monkeypatch.setattr(builtins, "open", flaky)
    with pytest.raises(ScanAborted, match="斷線"):
        scan(con, pics, home, workers=2)
    monkeypatch.undo()
    r = scan(con, pics, home)
    assert r.unchanged == 8 and r.extracted == 22 and r.failed == 0


def test_judgments_survive_rescan(con, pics, home):
    add(pics, "a.png", 1)
    add(pics, "half.jpg", 1, 0.5)
    add(pics, "third.jpg", 1, 0.35)
    add(pics, "tiny.jpg", 1, 0.13)  # 短邊 78：待確認
    scan(con, pics, home)
    match_images(con)
    assert names(con) == [["a.png", "half.jpg", "third.jpg"]] and names(con, "review") == [["a.png", "tiny.jpg"]]

    report.judge_group(con, report.groups(con, "review")[0]["id"], True)
    assert names(con) == [["a.png", "half.jpg", "third.jpg", "tiny.jpg"]] and names(con, "review") == []

    g = report.groups(con)[0]
    i = [m["rel_path"] for m in g["members"]].index("half.jpg")
    report.judge_group(con, g["id"], False, i)
    assert names(con) == [["a.png", "third.jpg", "tiny.jpg"]]

    scan(con, pics, home)
    match_images(con)
    assert names(con) == [["a.png", "third.jpg", "tiny.jpg"]]

    no = next(j for j in report.judgments(con) if not j["duplicate"])
    report.undo_judgment(con, no["a"], no["b"])
    assert "half.jpg" in names(con)[0]


def test_similar_screens_are_asked_once_and_copies_stay_with_their_original(con, pics, home):
    """只差日期的截圖不能判為重複，也不能兩兩各問一次；縮小版要跟著自己的原圖。"""
    days = ("12", "23", "28")
    for d in days:
        im = screen(f"{d} July 2024")
        im.save(pics / f"{d}.png")
        im.resize((360, 640), Image.Resampling.LANCZOS).save(pics / f"{d}-small.jpg", quality=80)
    scan(con, pics, home)
    match_images(con)
    assert names(con) == [[f"{d}-small.jpg", f"{d}.png"] for d in days]
    review = report.groups(con, "review")
    assert [len(g["members"]) for g in review] == [3]

    report.judge_group(con, review[0]["id"], False, 1)  # 只排除其中一張，另一張仍要問
    for _ in range(2):  # 排除後才換下一個可能的代表
        assert [len(g["members"]) for g in report.groups(con, "review")] == [2]
        report.judge_group(con, report.groups(con, "review")[0]["id"], False)
    assert report.groups(con, "review") == [] and len(names(con)) == 3


def test_match_reuses_previous_verification(con, pics, home):
    add(pics, "a.png", 1)
    add(pics, "half.jpg", 1, 0.5)
    scan(con, pics, home)
    assert match_images(con).verified == 1
    gid = report.groups(con)[0]["id"]
    assert match_images(con).verified == 0
    assert report.groups(con)[0]["id"] == gid


def test_only_one_job_at_a_time_and_cancel(con, pics, home, monkeypatch):
    monkeypatch.setattr(jobs, "BEAT", 0)
    for i in range(5):
        add(pics, f"{i}.png", i, 0.3)
    other = connect(home)
    with pytest.raises(jobs.Cancelled):
        with jobs.Job(con, "命令列") as job:
            with pytest.raises(jobs.JobBusy):
                jobs.Job(other, "圖形介面").__enter__()
            jobs.cancel(other)
            jobs.run_scans(con, home, [pics], job)
    assert jobs.current(other)["state"] == "stopped"
    with jobs.Job(other, "圖形介面") as job:
        ok, bad = jobs.run_scans(other, home, [pics], job)
    assert ok[0][1].seen == 5 and not bad
    other.close()


def test_export_escapes_formulas(con, pics, home):
    add(pics, "a.png", 1)
    add(pics, "half.jpg", 1, 0.5)
    scan(con, pics, home)
    match_images(con)
    rows = report.groups(con)
    assert report.to_csv(rows).count("\n") == 3
    rows[0]["members"][0]["root"] = "=cmd"
    assert "'=cmd" in report.to_csv(rows)
