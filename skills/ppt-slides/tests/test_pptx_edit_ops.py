from __future__ import annotations

from pathlib import Path

import pptx_edit as pe
import pytest
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Pt

PX = pe.EMU_PER_PX


def new_deck() -> Presentation:
    presentation = Presentation()
    presentation.slide_width = Emu(1280 * PX)
    presentation.slide_height = Emu(720 * PX)
    return presentation


def add_page(presentation: Presentation, notes: str = ""):
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    if notes:
        slide.notes_slide.notes_text_frame.text = notes
    return slide


def add_text(shapes, text: str, left=88, top=104, width=1104, height=62, size_pt=39, bold=True):
    box = shapes.add_textbox(Emu(left * PX), Emu(top * PX), Emu(width * PX), Emu(height * PX))
    frame = box.text_frame
    frame.word_wrap = True
    run = frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string("12372A")
    return box


def set_xfrm(group, off, ext, ch_off, ch_ext) -> None:
    xfrm = group._element.grpSpPr.xfrm
    xfrm.off.x, xfrm.off.y = Emu(off[0] * PX), Emu(off[1] * PX)
    xfrm.ext.cx, xfrm.ext.cy = Emu(ext[0] * PX), Emu(ext[1] * PX)
    xfrm.chOff.x, xfrm.chOff.y = Emu(ch_off[0] * PX), Emu(ch_off[1] * PX)
    xfrm.chExt.cx, xfrm.chExt.cy = Emu(ch_ext[0] * PX), Emu(ch_ext[1] * PX)


def deck_with_text(tmp_path: Path, text: str = "网关是流量的唯一入口") -> Path:
    presentation = new_deck()
    add_text(add_page(presentation).shapes, text)
    path = tmp_path / "deck.pptx"
    presentation.save(path)
    return path


def make_png(path: Path, size: tuple[int, int]) -> Path:
    Image.new("RGB", size, "red").save(path)
    return path


# --------------------------------------------------------------------------
# 单位与颜色
# --------------------------------------------------------------------------


def test_px_to_emu_and_pt():
    assert pe.px_to_emu(100) == 100 * PX
    assert pe.px_to_emu(10.4) == round(10.4 * PX)
    assert pe.px_to_pt(52).pt == pytest.approx(39)  # dump 里的 52px 就是 39pt


def test_rgb_accepts_hex_with_or_without_hash():
    assert str(pe._rgb("12372a")) == "12372A"
    assert str(pe._rgb("#C8442C")) == "C8442C"


@pytest.mark.parametrize("bad", ["12372", "GGGGGG", "1234567", ""])
def test_rgb_rejects_non_hex(bad):
    with pytest.raises(pe.EditError, match="6 位十六进制"):
        pe._rgb(bad)


# --------------------------------------------------------------------------
# Deck 与形状引用
# --------------------------------------------------------------------------


def test_deck_opens_and_saves_once(tmp_path):
    path = deck_with_text(tmp_path)
    deck = pe.Deck.open(path)
    deck.shape(1, label="0").shape.text_frame.paragraphs[0].runs[0].text = "改过的标题"
    deck.shape(1, label="0").shape.top = Emu(200 * PX)
    out = tmp_path / "out.pptx"
    deck.save(out)
    assert pe.dump(out, []) == pe.dump(out, []).replace(
        "「网关是流量的唯一入口」", "「改过的标题」"
    )


def test_deck_accepts_string_paths(tmp_path):
    """agent 写库调用时自然会用字符串，不能因为不是 Path 就炸。"""
    path = deck_with_text(tmp_path)
    deck = pe.Deck.open_for_edit(str(path), str(tmp_path / "out.pptx"))
    deck.shape(1, label="0").shape.top = Emu(200 * PX)
    deck.save(str(tmp_path / "out.pptx"))
    assert "@88,200" in pe.dump(tmp_path / "out.pptx", [])


def test_deck_refuses_to_write_over_the_input(tmp_path):
    path = deck_with_text(tmp_path)
    with pytest.raises(pe.EditError, match="不改原文件"):
        pe.Deck.open_for_edit(path, path)


def test_deck_rejects_missing_file(tmp_path):
    with pytest.raises(pe.EditError, match="找不到文件"):
        pe.Deck.open(tmp_path / "nope.pptx")


def test_deck_rejects_page_out_of_range(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match="没有第 2 页"):
        deck.slide(2)


def test_resolve_shape_by_label_and_by_id(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    by_label = deck.shape(1, label="0")
    by_id = deck.shape(1, shape_id=by_label.shape.shape_id)
    assert by_label.shape._element is by_id.shape._element
    assert by_label.label == by_id.label == "0"


def test_resolve_shape_requires_exactly_one_reference(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match="二选一"):
        deck.shape(1)
    with pytest.raises(pe.EditError, match="二选一"):
        deck.shape(1, label="0", shape_id=2)


def test_resolve_shape_reports_unknown_shape_id(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match="没有 shape_id=999"):
        deck.shape(1, shape_id=999)


def test_resolve_shape_reaches_group_children_by_id(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    group = slide.shapes.add_group_shape()
    child = add_text(group.shapes, "组里的标题")
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    deck = pe.Deck.open(path)
    ref = deck.shape(1, shape_id=child.shape_id)
    assert ref.label == "0.0"
    assert ref.group is not None


def test_resolve_shape_rejects_non_numeric_label(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match="应是数字"):
        deck.shape(1, label="a")


def test_resolve_shape_rejects_child_of_non_group(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match="前一级不是组合"):
        deck.shape(1, label="0.1")


def test_resolve_shape_rejects_label_out_of_range(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match=r"没有形状 \[5\]"):
        deck.shape(1, label="5")


# --------------------------------------------------------------------------
# find
# --------------------------------------------------------------------------


def test_find_returns_every_candidate_with_both_references(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "写完再改")
    add_text(slide.shapes, "写完再改也来得及", top=200)
    add_text(add_page(presentation).shapes, "写完再改")
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    hits = pe.find_text(Presentation(str(path)), "写完再改")
    assert [hit["page"] for hit in hits] == [1, 1, 2]
    assert [hit["label"] for hit in hits] == ["0", "1", "0"]
    assert hits[0]["shape_id"] != hits[1]["shape_id"]
    assert hits[0]["kind"] == "文本框"
    assert hits[0]["text"] == "写完再改"


def test_find_is_case_insensitive_and_covers_groups_and_tables(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "Run /To-Tickets")
    group = slide.shapes.add_group_shape()
    add_text(group.shapes, "组里的 /to-tickets")
    table = slide.shapes.add_table(1, 1, Emu(88 * PX), Emu(400 * PX), Emu(400 * PX), Emu(60 * PX))
    table.table.cell(0, 0).text = "/TO-TICKETS"
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    hits = pe.find_text(Presentation(str(path)), "/to-tickets")
    assert [hit["label"] for hit in hits] == ["0", "1.0", "2"]


def test_find_can_limit_to_pages_and_returns_nothing_when_absent(tmp_path):
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "第一页")
    add_text(add_page(presentation).shapes, "第二页")
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    assert pe.find_text(Presentation(str(path)), "第二页", [2])[0]["page"] == 2
    assert pe.find_text(Presentation(str(path)), "第三页") == []


def test_find_rejects_empty_text(tmp_path):
    presentation = new_deck()
    add_page(presentation)
    with pytest.raises(pe.EditError, match="不能为空"):
        pe.find_text(presentation, "")


def test_find_cli_prints_all_candidates(tmp_path, capsys):
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "写完再改")
    add_text(slide.shapes, "写完再改也来得及", top=200)
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    assert pe.main(["find", str(path), "--text", "写完再改"]) == pe.EXIT_OK
    out = capsys.readouterr().out
    assert "第 1 页 [0] (id=" in out
    assert "第 1 页 [1] (id=" in out
    assert "共 2 处候选" in out


def test_find_cli_reports_zero_hits_instead_of_guessing(tmp_path, capsys):
    path = deck_with_text(tmp_path)
    assert pe.main(["find", str(path), "--text", "不存在的话"]) == pe.EXIT_ERROR
    assert "没有形状含" in capsys.readouterr().err


# --------------------------------------------------------------------------
# set-geom
# --------------------------------------------------------------------------


def test_set_geom_moves_and_resizes(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    ref = deck.shape(1, label="0")
    pe.set_geom(ref, left=10, top=20, width=30, height=40)
    assert (ref.shape.left, ref.shape.top) == (10 * PX, 20 * PX)
    assert (ref.shape.width, ref.shape.height) == (30 * PX, 40 * PX)


def test_set_geom_needs_at_least_one_value(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match="至少给一个"):
        pe.set_geom(deck.shape(1, label="0"))


def test_set_geom_on_group_child_uses_page_coordinates(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    group = slide.shapes.add_group_shape()
    add_text(group.shapes, "组里的标题", left=0, top=0, width=100, height=50)
    # 组合把 1280×720 的子空间缩成 640×360 放在 (100,100)
    set_xfrm(group, (100, 100), (640, 360), (0, 0), (1280, 720))
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    deck = pe.Deck.open(path)
    ref = deck.shape(1, label="0.0")
    pe.set_geom(ref, top=300)  # 页面上的 300px
    out = tmp_path / "out.pptx"
    deck.save(out)

    # 页面坐标：100 + (子坐标 - 0) / 2 = 300 → 子坐标 400
    assert ref.shape.top == 400 * PX
    dumped = pe.dump(out, [])
    assert "  - [0.0] (id=" in dumped
    assert "@100,300 50×25" in dumped


def test_set_geom_cli(tmp_path, capsys):
    path = deck_with_text(tmp_path)
    out = tmp_path / "out.pptx"
    assert (
        pe.main(
            [
                "set-geom",
                str(path),
                "--page",
                "1",
                "--shape",
                "0",
                "--top",
                "442",
                "--out",
                str(out),
            ]
        )
        == pe.EXIT_OK
    )
    assert "已改第 1 页 [0]" in capsys.readouterr().out
    assert "@88,442" in pe.dump(out, [])


def test_set_geom_cli_accepts_shape_id(tmp_path):
    path = deck_with_text(tmp_path)
    out = tmp_path / "out.pptx"
    shape_id = Presentation(str(path)).slides[0].shapes[0].shape_id
    assert (
        pe.main(
            [
                "set-geom",
                str(path),
                "--page",
                "1",
                "--shape-id",
                str(shape_id),
                "--top",
                "442",
                "--out",
                str(out),
            ]
        )
        == pe.EXIT_OK
    )
    assert "@88,442" in pe.dump(out, [])


def test_shape_id_survives_deleting_another_shape(tmp_path):
    """shape_id 稳定，位置下标会漂——这正是两种引用并存的理由。"""
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "要保留的")
    add_text(slide.shapes, "要删掉的", top=200)
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    deck = pe.Deck.open(path)
    keep = deck.shape(1, label="0")
    keep_id = keep.shape.shape_id
    pe.delete_shape(deck.shape(1, label="1"))
    out = tmp_path / "out.pptx"
    deck.save(out)

    again = pe.Deck.open(out)
    assert again.shape(1, shape_id=keep_id).shape.text_frame.text == "要保留的"
    assert again.shape(1, label="0").shape.shape_id == keep_id


# --------------------------------------------------------------------------
# set-style
# --------------------------------------------------------------------------


def test_set_style_changes_every_run_by_default(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    shape = deck.shape(1, label="0").shape
    frame = shape.text_frame
    frame.paragraphs[0].add_run().text = "第二段 run"

    assert pe.set_style(shape, color="C8442C", size=52, bold=0, font="Songti SC") == 2
    for run in frame.paragraphs[0].runs:
        assert str(run.font.color.rgb) == "C8442C"
        assert run.font.size.pt == pytest.approx(39)
        assert run.font.bold is False
        assert run.font.name == "Songti SC"
        assert run.font._rPr.find(pe.qn("a:ea")).get("typeface") == "Songti SC"


def test_set_style_can_target_one_run(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    shape = deck.shape(1, label="0").shape
    shape.text_frame.paragraphs[0].add_run().text = "第二段 run"

    assert pe.set_style(shape, color="C8442C", run=1) == 1
    runs = shape.text_frame.paragraphs[0].runs
    assert str(runs[0].font.color.rgb) == "12372A"
    assert str(runs[1].font.color.rgb) == "C8442C"


def test_set_style_rejects_run_out_of_range(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    with pytest.raises(pe.EditError, match="第 3 个 run 不存在"):
        pe.set_style(deck.shape(1, label="0").shape, color="C8442C", run=3)


def test_set_style_rejects_shape_without_text(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_picture(str(make_png(tmp_path / "a.png", (4, 2))), Emu(0), Emu(0))
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    deck = pe.Deck.open(path)
    with pytest.raises(pe.EditError, match="没有文字可改样式"):
        pe.set_style(deck.shape(1, label="0").shape, color="C8442C")


def test_set_style_rejects_shape_without_runs(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    slide.shapes.add_textbox(Emu(0), Emu(0), Emu(100 * PX), Emu(100 * PX))
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    deck = pe.Deck.open(path)
    with pytest.raises(pe.EditError, match="没有 run"):
        pe.set_style(deck.shape(1, label="0").shape, color="C8442C")


def test_set_style_cli(tmp_path, capsys):
    path = deck_with_text(tmp_path)
    out = tmp_path / "out.pptx"
    code = pe.main(
        [
            "set-style",
            str(path),
            "--page",
            "1",
            "--shape",
            "0",
            "--color",
            "C8442C",
            "--size",
            "40",
            "--bold",
            "0",
            "--out",
            str(out),
        ]
    )
    assert code == pe.EXIT_OK
    assert "的 1 个 run" in capsys.readouterr().out
    assert "40px/400 #C8442C" in pe.dump(out, [])


# --------------------------------------------------------------------------
# split-run
# --------------------------------------------------------------------------


def test_split_run_keeps_every_property_but_color(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    shape = deck.shape(1, label="0").shape
    run = shape.text_frame.paragraphs[0].runs[0]
    run.font.name = "Menlo"

    first, second = pe.split_run(shape, 0, 2, color="C8442C")
    assert first.text == "网关"
    assert second.text == "是流量的唯一入口"
    for item in (first, second):
        assert item.font.name == "Menlo"
        assert item.font.size.pt == pytest.approx(39)
        assert item.font.bold is True
    assert str(first.font.color.rgb) == "12372A"
    assert str(second.font.color.rgb) == "C8442C"


def test_split_run_counts_runs_across_paragraphs(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    shape = deck.shape(1, label="0").shape
    shape.text_frame.add_paragraph().add_run().text = "第二段"

    first, second = pe.split_run(shape, 1, 1)
    assert first.text == "第"
    assert second.text == "二段"


def test_split_run_rejects_bad_positions(tmp_path):
    deck = pe.Deck.open(deck_with_text(tmp_path))
    shape = deck.shape(1, label="0").shape
    with pytest.raises(pe.EditError, match="第 5 个 run 不存在"):
        pe.split_run(shape, 5, 1)
    with pytest.raises(pe.EditError, match="--at 要在 1 到 9 之间"):
        pe.split_run(shape, 0, 10)
    with pytest.raises(pe.EditError, match="--at 要在 1 到 9 之间"):
        pe.split_run(shape, 0, 0)


def test_split_run_cli(tmp_path, capsys):
    path = deck_with_text(tmp_path, "/triage 五个标签")
    out = tmp_path / "out.pptx"
    code = pe.main(
        [
            "split-run",
            str(path),
            "--page",
            "1",
            "--shape",
            "0",
            "--run",
            "0",
            "--at",
            "7",
            "--color",
            "C8442C",
            "--out",
            str(out),
        ]
    )
    assert code == pe.EXIT_OK
    assert "已拆第 1 页 [0]" in capsys.readouterr().out
    runs = Presentation(str(out)).slides[0].shapes[0].text_frame.paragraphs[0].runs
    assert [item.text for item in runs] == ["/triage", " 五个标签"]
    assert str(runs[1].font.color.rgb) == "C8442C"


# --------------------------------------------------------------------------
# 新增形状
# --------------------------------------------------------------------------


def test_add_text_writes_lines_as_paragraphs_with_full_style(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    box = pe.add_text(slide, 88, 600, 400, 80, "第一行\n第二行", size=24, color="12372A", bold=1)
    assert box.text_frame.text == "第一行\n第二行"
    for run in box.text_frame.paragraphs[0].runs:
        assert run.font.size.pt == pytest.approx(18)
        assert run.font.bold is True
        assert str(run.font.color.rgb) == "12372A"


def test_add_text_without_style_leaves_defaults(tmp_path):
    presentation = new_deck()
    box = pe.add_text(add_page(presentation), 0, 0, 100, 40, "裸文字")
    assert box.text_frame.paragraphs[0].runs[0].font.size is None


def test_add_shape_fill_and_line(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    filled = pe.add_shape(slide, 10, 20, 30, 40, "rect", line="C8442C", fill="FFF4E0")
    assert str(filled.line.color.rgb) == "C8442C"
    assert str(filled.fill.fore_color.rgb) == "FFF4E0"
    assert (filled.left, filled.top) == (10 * PX, 20 * PX)


def test_add_shape_without_fill_is_transparent(tmp_path):
    presentation = new_deck()
    shape = pe.add_shape(add_page(presentation), 0, 0, 100, 40, "roundrect", line="0A0A0A")
    assert shape.fill.type is not None  # 显式置成无填充，不落主题默认色


def test_add_shape_rejects_unknown_kind(tmp_path):
    presentation = new_deck()
    with pytest.raises(pe.EditError, match="--kind 只支持"):
        pe.add_shape(add_page(presentation), 0, 0, 10, 10, "star")


def test_add_table_with_data(tmp_path):
    presentation = new_deck()
    frame = pe.add_table(add_page(presentation), 88, 400, 400, 60, 2, 2, "方案,成本;A,低")
    assert frame.table.cell(0, 0).text == "方案"
    assert frame.table.cell(1, 1).text == "低"


def test_add_table_without_data_is_empty(tmp_path):
    presentation = new_deck()
    frame = pe.add_table(add_page(presentation), 88, 400, 400, 60, 1, 2)
    assert frame.table.cell(0, 1).text == ""


def test_add_table_rejects_mismatched_data(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    with pytest.raises(pe.EditError, match="应是 2 行 × 2 列"):
        pe.add_table(slide, 0, 0, 100, 60, 2, 2, "只有一行")
    with pytest.raises(pe.EditError, match="至少是 1"):
        pe.add_table(slide, 0, 0, 100, 60, 0, 2)


def test_add_connector_with_line_color(tmp_path):
    presentation = new_deck()
    connector = pe.add_connector(add_page(presentation), 100, 100, 300, 100, line="0A0A0A")
    assert str(connector.line.color.rgb) == "0A0A0A"
    assert (connector.left, connector.width) == (100 * PX, 200 * PX)


@pytest.mark.parametrize(
    "argv",
    [
        [
            "add-text",
            "--left",
            "88",
            "--top",
            "600",
            "--width",
            "400",
            "--height",
            "40",
            "--text",
            "新增",
            "--size",
            "24",
            "--color",
            "12372A",
        ],
        [
            "add-shape",
            "--left",
            "500",
            "--top",
            "600",
            "--width",
            "200",
            "--height",
            "40",
            "--line",
            "C8442C",
        ],
        [
            "add-table",
            "--left",
            "88",
            "--top",
            "650",
            "--width",
            "400",
            "--height",
            "60",
            "--rows",
            "2",
            "--cols",
            "2",
            "--data",
            "方案,成本;A,低",
        ],
        ["add-connector", "--x1", "100", "--y1", "100", "--x2", "300", "--y2", "100"],
        ["delete-shape", "--shape", "0"],
    ],
)
def test_new_shape_commands_round_trip(tmp_path, capsys, argv):
    path = deck_with_text(tmp_path)
    out = tmp_path / "out.pptx"
    assert pe.main([argv[0], str(path), "--page", "1", *argv[1:], "--out", str(out)]) == pe.EXIT_OK
    assert out.is_file()
    assert "→" in capsys.readouterr().out


def test_add_text_cli_requires_explicit_style(tmp_path):
    """样式不显式给就会和原页对不上，所以 --size 和 --color 是必填。"""
    path = deck_with_text(tmp_path)
    with pytest.raises(SystemExit):
        pe.main(
            [
                "add-text",
                str(path),
                "--page",
                "1",
                "--left",
                "0",
                "--top",
                "0",
                "--width",
                "10",
                "--height",
                "10",
                "--text",
                "x",
                "--out",
                str(tmp_path / "o.pptx"),
            ]
        )


# --------------------------------------------------------------------------
# delete-shape
# --------------------------------------------------------------------------


def test_delete_shape_removes_it_and_frees_the_image(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "保留")
    slide.shapes.add_picture(str(make_png(tmp_path / "a.png", (4, 2))), Emu(0), Emu(300 * PX))
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    deck = pe.Deck.open(path)
    assert pe.delete_shape(deck.shape(1, label="1")) == "图片"
    out = tmp_path / "out.pptx"
    deck.save(out)

    reopened = Presentation(str(out))
    assert len(reopened.slides[0].shapes) == 1
    assert not [
        part
        for part in reopened.part.package.iter_parts()
        if str(part.partname).startswith("/ppt/media/")
    ]


def test_delete_shape_keeps_image_still_used_elsewhere(tmp_path):
    presentation = new_deck()
    slide = add_page(presentation)
    png = make_png(tmp_path / "a.png", (4, 2))
    slide.shapes.add_picture(str(png), Emu(0), Emu(0))
    slide.shapes.add_picture(str(png), Emu(0), Emu(300 * PX))
    path = tmp_path / "deck.pptx"
    presentation.save(path)

    deck = pe.Deck.open(path)
    pe.delete_shape(deck.shape(1, label="1"))
    out = tmp_path / "out.pptx"
    deck.save(out)

    reopened = Presentation(str(out))
    assert len(reopened.slides[0].shapes) == 1
    assert [
        part
        for part in reopened.part.package.iter_parts()
        if str(part.partname).startswith("/ppt/media/")
    ]
