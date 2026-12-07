from __future__ import annotations

from pathlib import Path

import check_deck as cd
import pptx_edit as pe
import pytest
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE_TYPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Pt

PX = pe.EMU_PER_PX
CANVAS = (1280 * PX, 720 * PX)


def new_deck() -> Presentation:
    presentation = Presentation()
    presentation.slide_width = Emu(CANVAS[0])
    presentation.slide_height = Emu(CANVAS[1])
    return presentation


def add_page(presentation: Presentation, notes: str = ""):
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    if notes:
        slide.notes_slide.notes_text_frame.text = notes
    return slide


def add_text(shapes, text: str, left=88, top=104, width=1104, height=62, size_pt=39, bold=True):
    box = shapes.add_textbox(Emu(left * PX), Emu(top * PX), Emu(width * PX), Emu(height * PX))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string("12372A")
    return box


def make_png(path: Path, size: tuple[int, int]) -> Path:
    Image.new("RGB", size, "red").save(path)
    return path


def add_arrow(slide, x1, y1, x2, y2, arrow=True):
    connector = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Emu(x1 * PX), Emu(y1 * PX), Emu(x2 * PX), Emu(y2 * PX)
    )
    if arrow:
        tail = OxmlElement("a:tailEnd")
        tail.set("type", "triangle")
        connector._element.spPr.get_or_add_ln().append(tail)
    return connector


def save(presentation: Presentation, tmp_path: Path, name: str = "deck.pptx") -> Path:
    path = tmp_path / name
    presentation.save(path)
    return path


# --------------------------------------------------------------------------
# 越界
# --------------------------------------------------------------------------


def test_bounds_reports_shape_past_the_right_edge(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, Emu(1200 * PX), Emu(100 * PX), Emu(200 * PX), Emu(40 * PX))

    found = cd.check_bounds(slide, 1, CANVAS, 0)
    assert len(found) == 1
    assert found[0].check == "越界"
    assert "右边超出 120px" in found[0].detail


def test_bounds_reports_negative_left_and_top(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, Emu(-30 * PX), Emu(-10 * PX), Emu(100 * PX), Emu(40 * PX))

    detail = cd.check_bounds(slide, 1, CANVAS, 0)[0].detail
    assert "左边超出 30px" in detail
    assert "顶边超出 10px" in detail


def test_bounds_ignores_tall_nominal_text_box(tmp_path):
    """无填充文本框的框高是名义值，文字只占顶部——按框高判会误报。"""
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "名义高度很大的标题", top=600, height=400)

    assert cd.check_bounds(slide, 1, CANVAS, 0) == []


def test_bounds_checks_bottom_of_filled_text_box(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    box = add_text(slide.shapes, "带底色的框", top=600, height=400)
    box.fill.solid()
    box.fill.fore_color.rgb = RGBColor.from_string("FFF4E0")

    found = cd.check_bounds(slide, 1, CANVAS, 0)
    assert len(found) == 1
    assert "底边超出 280px" in found[0].detail


def test_bounds_tolerance_swallows_small_overflow(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, Emu(1200 * PX), Emu(100 * PX), Emu(82 * PX), Emu(40 * PX))

    assert cd.check_bounds(slide, 1, CANVAS, 0)
    assert cd.check_bounds(slide, 1, CANVAS, 2) == []


def test_bounds_covers_group_children_in_page_coordinates(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    group = slide.shapes.add_group_shape()
    group.shapes.add_shape(1, Emu(1200 * PX), Emu(0), Emu(200 * PX), Emu(40 * PX))
    xfrm = group._element.grpSpPr.xfrm
    xfrm.off.x, xfrm.off.y = 0, 0
    xfrm.ext.cx, xfrm.ext.cy = Emu(1280 * PX), Emu(720 * PX)
    xfrm.chOff.x, xfrm.chOff.y = 0, 0
    xfrm.chExt.cx, xfrm.chExt.cy = Emu(1280 * PX), Emu(720 * PX)

    found = cd.check_bounds(slide, 1, CANVAS, 0)
    assert [item.label for item in found] == ["0.0"]


# --------------------------------------------------------------------------
# 图片
# --------------------------------------------------------------------------


def test_picture_upscaled_is_reported(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    png = make_png(tmp_path / "a.png", (100, 50))
    slide.shapes.add_picture(str(png), Emu(0), Emu(0), Emu(300 * PX), Emu(150 * PX))

    found = cd.check_pictures(slide, 1, 96, 0.01)
    assert [item.check for item in found] == ["图片被放大"]
    assert "有效 DPI 32×32" in found[0].detail


def test_picture_at_native_size_is_clean(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    png = make_png(tmp_path / "a.png", (100, 50))
    slide.shapes.add_picture(str(png), Emu(0), Emu(0), Emu(100 * PX), Emu(50 * PX))

    assert cd.check_pictures(slide, 1, 96, 0.01) == []


def test_picture_stretched_is_reported(tmp_path):
    """两轴都没放大、只是比例不对——只报失配，不报糊。"""
    presentation = new_deck()
    slide = add_page(presentation)
    png = make_png(tmp_path / "a.png", (100, 50))
    slide.shapes.add_picture(str(png), Emu(0), Emu(0), Emu(40 * PX), Emu(50 * PX))

    found = cd.check_pictures(slide, 1, 96, 0.01)
    assert [item.check for item in found] == ["图片宽高比失配"]
    assert "相差 60.0%" in found[0].detail


def test_picture_crop_is_accounted_for(tmp_path):
    """裁掉一半再按原比例显示，不该报失配。"""
    presentation = new_deck()
    slide = add_page(presentation)
    png = make_png(tmp_path / "a.png", (100, 50))
    picture = slide.shapes.add_picture(str(png), Emu(0), Emu(0), Emu(100 * PX), Emu(25 * PX))
    picture.crop_top = 0.5
    picture.crop_bottom = 0.5

    assert cd.check_pictures(slide, 1, 96, 0.01) == []


def test_picture_fully_cropped_is_skipped(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    png = make_png(tmp_path / "a.png", (100, 50))
    picture = slide.shapes.add_picture(str(png), Emu(0), Emu(0), Emu(100 * PX), Emu(50 * PX))
    picture.crop_top = 0.5
    picture.crop_bottom = 0.5

    assert cd.check_pictures(slide, 1, 96, 0.01) == []


# --------------------------------------------------------------------------
# 连接线
# --------------------------------------------------------------------------


def test_connector_is_a_line_shape(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    connector = add_arrow(slide, 0, 0, 100, 0)
    assert connector.shape_type == MSO_SHAPE_TYPE.LINE


def test_arrow_ending_on_a_shape_edge_is_clean(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, Emu(0), Emu(100 * PX), Emu(100 * PX), Emu(100 * PX))
    slide.shapes.add_shape(1, Emu(300 * PX), Emu(100 * PX), Emu(200 * PX), Emu(100 * PX))
    add_arrow(slide, 100, 150, 300, 150)  # 起点在左矩形右边、终点在右矩形左边

    assert cd.check_connectors(slide, 1, 2, CANVAS) == []


def test_arrow_ending_on_a_center_line_is_clean(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, Emu(0), Emu(100 * PX), Emu(100 * PX), Emu(100 * PX))
    slide.shapes.add_shape(1, Emu(300 * PX), Emu(100 * PX), Emu(200 * PX), Emu(100 * PX))
    add_arrow(slide, 100, 150, 400, 150)  # 终点落在右矩形的水平中线

    assert cd.check_connectors(slide, 1, 2, CANVAS) == []


def test_arrow_ending_in_free_space_is_reported(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, Emu(300 * PX), Emu(100 * PX), Emu(200 * PX), Emu(100 * PX))
    add_arrow(slide, 100, 400, 500, 400)

    found = cd.check_connectors(slide, 1, 2, CANVAS)
    assert len(found) == 2  # 起点和终点都没落上
    assert {item.detail.split()[0] for item in found} == {"起点", "终点"}


def test_plain_line_without_arrowhead_is_skipped(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    add_arrow(slide, 100, 400, 500, 400, arrow=False)

    assert cd.check_connectors(slide, 1, 2, CANVAS) == []


def test_full_page_background_is_not_an_alignment_target(tmp_path):
    """铺满整页的底色块不算对齐目标，否则画布边缘会被当成「对齐」。"""
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, 0, 0, Emu(1280 * PX), Emu(720 * PX))
    add_arrow(slide, 0, 360, 1280, 360)

    found = cd.check_connectors(slide, 1, 2, CANVAS)
    assert len(found) == 2


# --------------------------------------------------------------------------
# 碎片 run
# --------------------------------------------------------------------------


def test_adjacent_identical_runs_are_reported(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    box = add_text(slide.shapes, "前半")
    second = box.text_frame.paragraphs[0].add_run()
    second.text = "后半"
    second.font.size = Pt(39)
    second.font.bold = True
    second.font.color.rgb = RGBColor.from_string("12372A")

    found = cd.check_fragment_runs(slide, 1)
    assert len(found) == 1
    assert "「前半」与「后半」" in found[0].detail


def test_runs_differing_in_bold_are_kept(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    box = add_text(slide.shapes, "前半", bold=False)
    second = box.text_frame.paragraphs[0].add_run()
    second.text = "后半"
    second.font.size = Pt(39)
    second.font.bold = True
    second.font.color.rgb = RGBColor.from_string("12372A")

    assert cd.check_fragment_runs(slide, 1) == []


def test_runs_differing_in_color_are_kept(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    box = add_text(slide.shapes, "前半")
    second = box.text_frame.paragraphs[0].add_run()
    second.text = "后半"
    second.font.size = Pt(39)
    second.font.bold = True
    second.font.color.rgb = RGBColor.from_string("C8442C")

    assert cd.check_fragment_runs(slide, 1) == []


def test_empty_runs_are_not_compared(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    box = add_text(slide.shapes, "前半")
    box.text_frame.paragraphs[0].add_run().text = ""

    assert cd.check_fragment_runs(slide, 1) == []


def test_theme_colored_runs_are_compared_without_crashing(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    box = slide.shapes.add_textbox(Emu(0), Emu(0), Emu(400 * PX), Emu(60 * PX))
    for text in ("前半", "后半"):
        run = box.text_frame.paragraphs[0].add_run()
        run.text = text
        run.font.color.theme_color = 1  # 主题色

    assert len(cd.check_fragment_runs(slide, 1)) == 1


# --------------------------------------------------------------------------
# 术语残留
# --------------------------------------------------------------------------


def test_banned_words_hit_text_and_notes(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation, notes="这里讲的是工单系统。")
    add_text(slide.shapes, "先建票，再排纪律")

    found = cd.check_banned_words(slide, 1, ["工单", "票", "纪律", "旁路"])
    assert [(item.label, "命中" in item.detail) for item in found] == [
        ("0", True),
        ("0", True),
        ("讲", True),
    ]
    assert "命中「工单」" in found[2].detail


def test_banned_words_cover_group_children_and_tables(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    group = slide.shapes.add_group_shape()
    add_text(group.shapes, "组里的工单")
    table = slide.shapes.add_table(1, 1, Emu(0), Emu(400 * PX), Emu(400 * PX), Emu(60 * PX))
    table.table.cell(0, 0).text = "表格里的票"

    found = cd.check_banned_words(slide, 1, ["工单", "票"])
    assert [item.label for item in found] == ["0.0", "1"]


def test_banned_words_absent_is_clean(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation, notes="讲稿里没有禁用词。")
    add_text(slide.shapes, "正文里也没有")

    assert cd.check_banned_words(slide, 1, ["工单"]) == []


def test_read_word_list_skips_blanks_and_comments(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("# 注释\n工单\n\n  票  \n", encoding="utf-8")
    assert cd.read_word_list(path) == ["工单", "票"]


def test_read_word_list_rejects_missing_and_empty(tmp_path):
    with pytest.raises(cd.EditError, match="找不到词表"):
        cd.read_word_list(tmp_path / "nope.txt")
    empty = tmp_path / "empty.txt"
    empty.write_text("# 只有注释\n", encoding="utf-8")
    with pytest.raises(cd.EditError, match="词表是空的"):
        cd.read_word_list(empty)


# --------------------------------------------------------------------------
# 整份与报告
# --------------------------------------------------------------------------


def test_check_deck_collects_every_check(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation, notes="讲稿里有工单")
    slide.shapes.add_shape(1, Emu(1200 * PX), Emu(100 * PX), Emu(200 * PX), Emu(40 * PX))
    slide.shapes.add_picture(
        str(make_png(tmp_path / "a.png", (100, 50))), Emu(0), Emu(0), Emu(300 * PX), Emu(300 * PX)
    )
    add_arrow(slide, 100, 400, 500, 400)
    box = add_text(slide.shapes, "前半", top=500)
    second = box.text_frame.paragraphs[0].add_run()
    second.text = "后半"
    second.font.size = Pt(39)
    second.font.bold = True
    second.font.color.rgb = RGBColor.from_string("12372A")
    path = save(presentation, tmp_path)

    findings = cd.check_deck(path, words=["工单"])
    assert {item.check for item in findings} == {
        "越界",
        "图片被放大",
        "图片宽高比失配",
        "连接线端点未对齐",
        "碎片 run",
        "术语残留",
    }


def test_check_deck_can_limit_pages(tmp_path):
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "第一页")
    second = add_page(presentation)
    second.shapes.add_shape(1, Emu(1200 * PX), Emu(100 * PX), Emu(200 * PX), Emu(40 * PX))
    path = save(presentation, tmp_path)

    assert cd.check_deck(path) != []
    assert cd.check_deck(path, pages=[1]) == []


def test_check_deck_rejects_bad_input(tmp_path):
    presentation = new_deck()
    add_page(presentation)
    path = save(presentation, tmp_path)
    with pytest.raises(cd.EditError, match="没有第 2 页"):
        cd.check_deck(path, pages=[2])
    with pytest.raises(cd.EditError, match="找不到文件"):
        cd.check_deck(tmp_path / "nope.pptx")


def test_format_report_groups_by_check(tmp_path):
    path = tmp_path / "deck.pptx"
    findings = [
        cd.Finding("越界", 1, "0", "2", "右边超出 10px"),
        cd.Finding("碎片 run", 3, "1", "5", "「a」与「b」"),
        cd.Finding("越界", 2, "0", "3", "底边超出 20px"),
    ]
    report = cd.format_report(path, findings, 3)
    assert report.splitlines()[0] == "deck.pptx  检查了 3 页"
    assert "## 越界（2 处）" in report
    assert "## 碎片 run（1 处）" in report
    assert report.endswith("共 3 处")
    assert "- 第 1 页 [0] (id=2) 右边超出 10px" in report


def test_format_report_when_clean(tmp_path):
    assert cd.format_report(tmp_path / "deck.pptx", [], 5).endswith("没有发现问题")


def test_main_reports_and_returns_ok(tmp_path, capsys):
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "干净的一页")
    path = save(presentation, tmp_path)

    assert cd.main([str(path)]) == cd.EXIT_OK
    assert "没有发现问题" in capsys.readouterr().out


def test_main_fail_on_hit(tmp_path, capsys):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_shape(1, Emu(1200 * PX), Emu(100 * PX), Emu(200 * PX), Emu(40 * PX))
    path = save(presentation, tmp_path)

    assert cd.main([str(path)]) == cd.EXIT_OK
    capsys.readouterr()
    assert cd.main([str(path), "--fail-on-hit"]) == cd.EXIT_HITS


def test_main_with_word_list_and_page(tmp_path, capsys):
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "第一页有工单")
    add_text(add_page(presentation).shapes, "第二页有工单")
    path = save(presentation, tmp_path)
    words = tmp_path / "words.txt"
    words.write_text("工单\n", encoding="utf-8")

    assert cd.main([str(path), "--banned-words", str(words), "--page", "2"]) == cd.EXIT_OK
    out = capsys.readouterr().out
    assert "检查了 1 页" in out
    assert "第 2 页" in out
    assert "第 1 页" not in out


def test_check_deck_accepts_string_path(tmp_path):
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "干净的一页")
    path = save(presentation, tmp_path)

    assert cd.check_deck(str(path)) == []
    assert cd.format_report(str(path), [], 1).startswith("deck.pptx")


def test_read_word_list_accepts_string_path(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("工单\n", encoding="utf-8")
    assert cd.read_word_list(str(path)) == ["工单"]


def test_main_reports_missing_file(tmp_path, capsys):
    assert cd.main([str(tmp_path / "nope.pptx")]) == cd.EXIT_ERROR
    assert "检查失败" in capsys.readouterr().err


def test_main_accepts_threshold_overrides(tmp_path, capsys):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_picture(
        str(make_png(tmp_path / "a.png", (100, 50))), Emu(0), Emu(0), Emu(110 * PX), Emu(55 * PX)
    )
    path = save(presentation, tmp_path)

    assert cd.main([str(path), "--min-dpi", "80"]) == cd.EXIT_OK
    assert "没有发现问题" in capsys.readouterr().out
    assert cd.main([str(path), "--min-dpi", "120"]) == cd.EXIT_OK
    assert "图片被放大" in capsys.readouterr().out


def test_main_accepts_aspect_tolerance(tmp_path, capsys):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_picture(
        str(make_png(tmp_path / "a.png", (200, 100))),
        Emu(0),
        Emu(0),
        Emu(100 * PX),
        Emu(50.5 * PX),
    )
    path = save(presentation, tmp_path)

    assert cd.main([str(path)]) == cd.EXIT_OK
    assert "没有发现问题" in capsys.readouterr().out
    assert cd.main([str(path), "--aspect-tolerance", "0.001"]) == cd.EXIT_OK
    assert "图片宽高比失配" in capsys.readouterr().out
