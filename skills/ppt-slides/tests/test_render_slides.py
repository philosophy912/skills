from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import render_slides as rs


def make_pngs(outdir: Path, prefix: str = "page", count: int = 3) -> list[Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    paths = []
    for index in range(1, count + 1):
        path = outdir / f"{prefix}-{index}.png"
        path.write_bytes(b"fake")
        paths.append(path)
    return paths


def test_find_tool_missing(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(rs.RenderError, match="找不到 soffice"):
        rs.find_tool("soffice")


def test_find_tool_found(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    assert rs.find_tool("pdftoppm") == "/usr/bin/pdftoppm"


def test_renumber_pads_to_two_digits(tmp_path):
    pngs = make_pngs(tmp_path, count=9)
    numbered = rs.renumber(pngs, "page")
    assert [p.name for p in numbered] == [f"page-{i:02d}.png" for i in range(1, 10)]
    assert all(p.is_file() for p in numbered)


def test_clean_stale_removes_old_pages(tmp_path):
    make_pngs(tmp_path, count=2)
    rs.clean_stale(tmp_path, "page")
    assert not list(tmp_path.glob("page-*.png"))


def test_render_missing_file(tmp_path):
    with pytest.raises(rs.RenderError, match="没有这个文件"):
        rs.render(tmp_path / "nope.pptx", tmp_path / "out")


def test_render_converts_and_numbers(tmp_path, monkeypatch):
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"fake")
    outdir = tmp_path / "out"

    def fake_convert(pptx_path, workdir):
        pdf = workdir / (pptx_path.stem + ".pdf")
        pdf.write_bytes(b"pdf")
        return pdf

    def fake_pngs(pdf, target, dpi, prefix, pages=None):
        return make_pngs(target, prefix, count=4)

    monkeypatch.setattr(rs, "convert_to_pdf", fake_convert)
    monkeypatch.setattr(rs, "pdf_to_pngs", fake_pngs)

    pngs = rs.render(pptx, outdir)
    assert [p.name for p in pngs] == ["page-01.png", "page-02.png", "page-03.png", "page-04.png"]


def test_convert_to_pdf_missing_output(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: None)
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"fake")
    with pytest.raises(rs.RenderError, match="没有产出"):
        rs.convert_to_pdf(pptx, tmp_path)


def test_pdf_to_pngs_runs_pdftoppm(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    rs.pdf_to_pngs(tmp_path / "deck.pdf", tmp_path, 96, "page")
    assert calls[0][0].endswith("pdftoppm")
    assert "-png" in calls[0]
    assert "-f" not in calls[0]


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("23", [23]),
        ("23,31", [23, 31]),
        ("20-25", [20, 21, 22, 23, 24, 25]),
        ("20-22,31,20", [20, 21, 22, 31]),
        (" 3 , 1 ", [1, 3]),
    ],
)
def test_parse_pages(spec, expected):
    assert rs.parse_pages(spec) == expected


@pytest.mark.parametrize("spec", ["", "abc", "25-20", "0", "-3"])
def test_parse_pages_rejects_bad_spec(spec):
    with pytest.raises(rs.RenderError):
        rs.parse_pages(spec)


def test_page_ranges_groups_consecutive_pages():
    assert rs.page_ranges([1, 2, 3, 7, 9, 10]) == [(1, 3), (7, 7), (9, 10)]


def test_page_of_reads_the_number():
    assert rs._page_of(Path("out/page-07.png")) == 7
    assert rs._page_of(Path("out/my-page-12.png")) == 12
    assert rs._page_of(Path("out/page-cover.png")) is None


def test_pdf_to_pngs_with_pages_calls_pdftoppm_per_range(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        for page in range(int(cmd[cmd.index("-f") + 1]), int(cmd[cmd.index("-l") + 1]) + 1):
            (tmp_path / f"page-{page}.png").write_bytes(b"fake")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    make_pngs(tmp_path, count=2)  # 目录里已有第 1、2 页的旧图

    pngs = rs.pdf_to_pngs(tmp_path / "deck.pdf", tmp_path, 96, "page", [3, 4, 9])
    assert len(calls) == 2  # 3-4 一段，9 一段
    assert "-f" in calls[0] and "3" in calls[0] and "4" in calls[0]
    assert [p.name for p in pngs] == ["page-3.png", "page-4.png", "page-9.png"]


def test_renumber_skips_files_without_a_page_number(tmp_path):
    paths = make_pngs(tmp_path, count=2)
    stray = tmp_path / "page-cover.png"
    stray.write_bytes(b"fake")
    numbered = rs.renumber([*paths, stray], "page")
    assert [p.name for p in numbered] == ["page-01.png", "page-02.png"]
    assert stray.is_file()


def test_render_with_pages_keeps_other_pages(tmp_path, monkeypatch):
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"fake")
    outdir = tmp_path / "out"
    make_pngs(outdir, count=2)  # 之前渲过的第 1、2 页

    def fake_convert(pptx_path, workdir):
        pdf = workdir / (pptx_path.stem + ".pdf")
        pdf.write_bytes(b"pdf")
        return pdf

    def fake_pngs(pdf, target, dpi, prefix, pages=None):
        for page in pages:
            (target / f"{prefix}-{page}.png").write_bytes(b"fake")
        wanted = set(pages)
        return [p for p in sorted(target.glob(f"{prefix}-*.png")) if rs._page_of(p) in wanted]

    monkeypatch.setattr(rs, "convert_to_pdf", fake_convert)
    monkeypatch.setattr(rs, "pdf_to_pngs", fake_pngs)

    pngs = rs.render(pptx, outdir, pages=[23])
    assert [p.name for p in pngs] == ["page-23.png"]
    assert (outdir / "page-1.png").is_file()  # 之前渲的没被清掉
    assert (outdir / "page-2.png").is_file()


def test_main_with_pages_says_which_pages_it_rendered(tmp_path, capsys, monkeypatch):
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"fake")
    monkeypatch.setattr(rs, "render", lambda *a, **k: [tmp_path / "out" / "page-23.png"])
    code = rs.main([str(pptx), "--outdir", str(tmp_path / "out"), "--pages", "23,31"])
    assert code == rs.EXIT_OK
    out = capsys.readouterr().out
    assert "page-23.png" in out
    assert "本次只渲了第 23、31 页" in out


def test_main_rejects_bad_pages(tmp_path, capsys):
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"fake")
    code = rs.main([str(pptx), "--pages", "abc"])
    assert code == rs.EXIT_ERROR
    assert "渲染失败" in capsys.readouterr().err


def test_main_reports_missing_file(tmp_path, capsys):
    code = rs.main([str(tmp_path / "nope.pptx"), "--outdir", str(tmp_path / "out")])
    assert code == rs.EXIT_ERROR
    assert "渲染失败" in capsys.readouterr().err


def test_main_prints_pages(tmp_path, capsys, monkeypatch):
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"fake")
    monkeypatch.setattr(
        rs,
        "render",
        lambda *a, **k: [tmp_path / "out" / "page-01.png"],
    )
    code = rs.main([str(pptx), "--outdir", str(tmp_path / "out")])
    assert code == rs.EXIT_OK
    assert "page-01.png" in capsys.readouterr().out


@pytest.mark.skipif(shutil.which("soffice") is None, reason="需要 LibreOffice")
@pytest.mark.timeout(120)
def test_real_conversion(tmp_path):
    from pptx import Presentation

    presentation = Presentation()
    presentation.slides.add_slide(presentation.slide_layouts[6])
    deck = tmp_path / "deck.pptx"
    presentation.save(str(deck))

    pngs = rs.render(deck, tmp_path / "out")
    assert len(pngs) == 1
    assert pngs[0].stat().st_size > 0
