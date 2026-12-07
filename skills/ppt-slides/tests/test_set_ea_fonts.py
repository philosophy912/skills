from __future__ import annotations

from pathlib import Path

import pytest
import set_ea_fonts as sef
from pptx import Presentation
from pptx.util import Inches


def make_deck(path: Path) -> None:
    """造一份带中文、西文、表格的 deck。"""
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])

    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1))
    box.text_frame.text = "内部技术分享"

    latin = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(8), Inches(1))
    latin.text_frame.text = "Hello World"

    table = slide.shapes.add_table(2, 2, Inches(1), Inches(3), Inches(6), Inches(1)).table
    table.cell(0, 0).text = "标题"
    table.cell(1, 1).text = "value"

    presentation.save(str(path))


def all_runs(path: Path):
    presentation = Presentation(str(path))
    for slide in presentation.slides:
        for shape in slide.shapes:
            yield from sef.iter_text_frames(shape)


def test_has_cjk():
    assert sef.has_cjk("内部技术分享")
    assert sef.has_cjk("hello 世界")
    assert not sef.has_cjk("Hello World 123")
    assert not sef.has_cjk("")


def test_apply_sets_ea_on_every_run(tmp_path):
    deck = tmp_path / "deck.pptx"
    make_deck(deck)

    changed, total = sef.apply_cjk_font(deck, "SimHei")

    assert total > 0
    assert changed > 0
    for frame in all_runs(deck):
        for paragraph in frame.paragraphs:
            for run in paragraph.runs:
                ea = run.font._rPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}ea")
                assert ea is not None
                assert ea.get("typeface") == "SimHei"


def test_apply_is_idempotent(tmp_path):
    deck = tmp_path / "deck.pptx"
    make_deck(deck)

    sef.apply_cjk_font(deck, "SimHei")
    changed, total = sef.apply_cjk_font(deck, "SimHei")

    assert changed == 0
    assert total > 0


def test_main_without_in_place_fails(tmp_path):
    deck = tmp_path / "deck.pptx"
    make_deck(deck)

    assert sef.main([str(deck), "--cjk", "SimHei"]) == sef.EXIT_ERROR


def test_main_missing_file_fails(tmp_path):
    assert sef.main([str(tmp_path / "nope.pptx"), "--cjk", "SimHei"]) == sef.EXIT_ERROR


def test_main_writes_out_file(tmp_path):
    deck = tmp_path / "deck.pptx"
    make_deck(deck)
    out = tmp_path / "fixed.pptx"

    assert sef.main([str(deck), "--cjk", "SimHei", "--out", str(out)]) == sef.EXIT_OK
    assert out.is_file()
    # 原文件没被动
    for frame in all_runs(deck):
        for paragraph in frame.paragraphs:
            for run in paragraph.runs:
                assert (
                    run.font._rPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}ea")
                    is None
                )


def test_set_ea_font_without_rpr_is_skipped():
    """没有 rPr 的 run 跳过，不炸。"""

    class FakeFont:
        _rPr = None

    class FakeRun:
        font = FakeFont()

    assert sef.set_ea_font(FakeRun(), "SimHei") is False


def test_group_shape_runs_are_covered(tmp_path):
    """组合里的文字也要改到。"""
    deck = tmp_path / "deck.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    left = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(2), Inches(1))
    left.text_frame.text = "组里"
    right = slide.shapes.add_textbox(Inches(3), Inches(1), Inches(2), Inches(1))
    right.text_frame.text = "的字"
    slide.shapes.add_group_shape([left, right])
    presentation.save(str(deck))

    sef.apply_cjk_font(deck, "SimHei")

    found = []
    for frame in all_runs(deck):
        for paragraph in frame.paragraphs:
            for run in paragraph.runs:
                ea = run.font._rPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}ea")
                found.append((run.text, ea.get("typeface")))
    assert ("组里", "SimHei") in found
    assert ("的字", "SimHei") in found


def test_main_reports_failure(tmp_path, monkeypatch, capsys):
    deck = tmp_path / "deck.pptx"
    make_deck(deck)

    def boom(*_args, **_kwargs):
        raise RuntimeError("炸了")

    monkeypatch.setattr(sef, "apply_cjk_fonts", boom)

    assert sef.main([str(deck), "--cjk", "SimHei", "--in-place"]) == sef.EXIT_ERROR
    assert "炸了" in capsys.readouterr().err


@pytest.mark.parametrize("cjk", ["SimHei", "SimSun", "KaiTi"])
def test_main_in_place(tmp_path, cjk):
    deck = tmp_path / "deck.pptx"
    make_deck(deck)

    assert sef.main([str(deck), "--cjk", cjk, "--in-place"]) == sef.EXIT_OK
    for frame in all_runs(deck):
        for paragraph in frame.paragraphs:
            for run in paragraph.runs:
                ea = run.font._rPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}ea")
                assert ea.get("typeface") == cjk
