from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pptx_edit as pe
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Pt

PX = 9525  # 1280×720 画布上 1px 对应的 EMU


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


def add_text(
    shapes,
    text: str,
    left: int = 88,
    top: int = 104,
    width: int = 1104,
    height: int = 62,
    size_pt: int = 39,
    bold: bool = True,
    color: str = "12372A",
):
    box = shapes.add_textbox(Emu(left * PX), Emu(top * PX), Emu(width * PX), Emu(height * PX))
    frame = box.text_frame
    frame.word_wrap = True
    run = frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    return box


def add_picture(
    shapes, image: Path, left: int = 88, top: int = 300, width: int = 336, height: int = 260
):
    return shapes.add_picture(
        str(image), Emu(left * PX), Emu(top * PX), Emu(width * PX), Emu(height * PX)
    )


def make_png(path: Path, size: tuple[int, int], color: str) -> Path:
    Image.new("RGB", size, color).save(path)
    return path


def titles(path: Path) -> list[str]:
    """每页第一个形状的文字，按页序。"""
    presentation = Presentation(str(path))
    return [slide.shapes[0].text_frame.text for slide in presentation.slides]


def without_ids(text: str) -> str:
    """去掉 dump 里的 (id=…)，只留位置下标那一套断言。"""
    return re.sub(r"\(id=[^)]*\) ", "", text)


# --------------------------------------------------------------------------
# dump
# --------------------------------------------------------------------------


def test_dump_lists_pages_shapes_text_and_notes(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    png = make_png(tmp_path / "arch.png", (4, 2), "red")
    presentation = new_deck()
    first = add_page(presentation, notes="先讲问题，再给做法。")
    add_text(first.shapes, "网关是流量的唯一入口")
    add_picture(first.shapes, png)
    add_picture(first.shapes, make_png(tmp_path / "other.png", (2, 4), "blue"), left=500)
    second = add_page(presentation)
    add_text(second.shapes, "第二页", top=200, size_pt=24, bold=False)
    presentation.save(deck)

    assert pe.main(["dump", str(deck)]) == pe.EXIT_OK

    out = capsys.readouterr().out
    assert "2 页" in out
    assert "画布 1280×720" in out
    assert "## 第 1 页" in out
    assert "- [0] (id=2) 文本框" in out  # 每行同时给位置下标和 shape_id
    out = without_ids(out)
    assert "- [0] 文本框 @88,104 1104×62  52px/700 #12372A  「网关是流量的唯一入口」" in out
    assert "- [1] 图片 @88,300 336×260  4×2px" in out
    assert "- [2] 图片 @500,300 336×260  2×4px" in out
    assert out.split("4×2px ")[1][:8] != out.split("2×4px ")[1][:8]  # 两张图靠哈希区分
    assert "讲：先讲问题，再给做法。" in out
    assert "## 第 2 页" in out
    assert "- [0] 文本框 @88,200 1104×62  32px/400 #12372A  「第二页」" in out


def test_dump_can_limit_to_one_page(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "第一页")
    add_text(add_page(presentation).shapes, "第二页")
    presentation.save(deck)

    assert pe.main(["dump", str(deck), "--page", "2"]) == pe.EXIT_OK

    out = capsys.readouterr().out
    assert "## 第 2 页" in out
    assert "第一页" not in out


def test_dump_shows_group_children_and_table_cells(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    group = slide.shapes.add_group_shape()
    add_text(group.shapes, "组里的标题", left=120, top=140)
    table = slide.shapes.add_table(2, 2, Emu(88 * PX), Emu(400 * PX), Emu(800 * PX), Emu(200 * PX))
    table.table.cell(0, 0).text = "方案"
    table.table.cell(0, 1).text = "成本"
    table.table.cell(1, 0).text = "A"
    table.table.cell(1, 1).text = "低"
    presentation.save(deck)

    assert pe.main(["dump", str(deck)]) == pe.EXIT_OK

    out = capsys.readouterr().out
    assert "- [0] (id=2) 组合 @" in out
    out = without_ids(out)
    assert "- [0] 组合 @" in out
    assert "  - [0.0] 文本框 @120,140 1104×62" in out
    assert "「组里的标题」" in out
    assert "- [1] 表格 @88,400 800×200  2×2" in out
    assert "| 方案 | 成本 |" in out
    assert "| A | 低 |" in out


def test_dump_maps_group_children_through_the_group_transform(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    group = slide.shapes.add_group_shape()
    add_text(group.shapes, "组里的标题", left=120, top=140)
    # 组合整体从 1280×720 缩到 1104×62：子形状按同一比例缩放平移。
    xfrm = group._element.grpSpPr.xfrm
    xfrm.chOff.x, xfrm.chOff.y = 0, 0
    xfrm.chExt.cx, xfrm.chExt.cy = Emu(1280 * PX), Emu(720 * PX)
    presentation.save(deck)

    assert pe.main(["dump", str(deck)]) == pe.EXIT_OK

    out = without_ids(capsys.readouterr().out)
    assert "  - [0.0] 文本框 @223.5,152.1 952.2×5.3" in out


def test_dump_rejects_page_out_of_range(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    presentation = new_deck()
    add_page(presentation)
    presentation.save(deck)

    assert pe.main(["dump", str(deck), "--page", "2"]) == pe.EXIT_ERROR
    assert "第 2 页" in capsys.readouterr().err


def test_dump_reports_missing_file(tmp_path, capsys):
    assert pe.main(["dump", str(tmp_path / "nope.pptx")]) == pe.EXIT_ERROR
    assert "找不到" in capsys.readouterr().err


# --------------------------------------------------------------------------
# replace-text
# --------------------------------------------------------------------------


def test_replace_text_keeps_run_formatting(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "赋能业务")
    presentation.save(deck)

    assert (
        pe.main(["replace-text", str(deck), "--old", "赋能", "--new", "帮助", "--out", str(out)])
        == pe.EXIT_OK
    )

    assert "1 处" in capsys.readouterr().out
    shape = Presentation(str(out)).slides[0].shapes[0]
    run = shape.text_frame.paragraphs[0].runs[0]
    assert run.text == "帮助业务"
    assert run.font.size == Pt(39)
    assert run.font.bold is True
    assert str(run.font.color.rgb) == "12372A"
    assert Presentation(str(deck)).slides[0].shapes[0].text_frame.text == "赋能业务"


def test_replace_text_can_limit_to_one_page(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "赋能业务")
    add_text(add_page(presentation).shapes, "赋能团队")
    presentation.save(deck)

    code = pe.main(
        [
            "replace-text",
            str(deck),
            "--old",
            "赋能",
            "--new",
            "帮助",
            "--page",
            "2",
            "--out",
            str(out),
        ]
    )

    assert code == pe.EXIT_OK
    assert titles(out) == ["赋能业务", "帮助团队"]


def test_replace_text_covers_groups_tables_and_notes(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    slide = add_page(presentation, notes="这页讲赋能。")
    group = slide.shapes.add_group_shape()
    add_text(group.shapes, "组里赋能")
    table = slide.shapes.add_table(1, 1, Emu(88 * PX), Emu(400 * PX), Emu(800 * PX), Emu(200 * PX))
    table.table.cell(0, 0).text = "表格赋能"
    presentation.save(deck)

    code = pe.main(
        ["replace-text", str(deck), "--old", "赋能", "--new", "帮助", "--notes", "--out", str(out)]
    )

    assert code == pe.EXIT_OK
    assert "3 处" in capsys.readouterr().out
    result = Presentation(str(out)).slides[0]
    assert result.shapes[0].shapes[0].text_frame.text == "组里帮助"
    assert result.shapes[1].table.cell(0, 0).text == "表格帮助"
    assert result.notes_slide.notes_text_frame.text == "这页讲帮助。"


def test_replace_text_leaves_notes_alone_by_default(tmp_path):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_text(add_page(presentation, notes="这页讲赋能。").shapes, "赋能业务")
    presentation.save(deck)

    assert (
        pe.main(["replace-text", str(deck), "--old", "赋能", "--new", "帮助", "--out", str(out)])
        == pe.EXIT_OK
    )

    assert Presentation(str(out)).slides[0].notes_slide.notes_text_frame.text == "这页讲赋能。"


def test_replace_text_reports_when_nothing_matches(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "赋能业务")
    presentation.save(deck)

    code = pe.main(["replace-text", str(deck), "--old", "闭环", "--new", "流程", "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "没有找到「闭环」" in capsys.readouterr().err
    assert not out.exists()


def test_replace_text_reports_matches_split_across_runs(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "赋能业务")
    split = slide.shapes.add_textbox(Emu(88 * PX), Emu(300 * PX), Emu(1104 * PX), Emu(62 * PX))
    first = split.text_frame.paragraphs[0].add_run()
    first.text = "赋"
    second = split.text_frame.paragraphs[0].add_run()
    second.text = "能团队"
    presentation.save(deck)

    code = pe.main(["replace-text", str(deck), "--old", "赋能", "--new", "帮助", "--out", str(out)])

    assert code == pe.EXIT_OK
    printed = capsys.readouterr().out
    assert "1 处" in printed
    assert "跨 run" in printed
    assert "第 1 页 [1]" in printed
    texts = [shape.text_frame.text for shape in Presentation(str(out)).slides[0].shapes]
    assert texts == ["帮助业务", "赋能团队"]


def test_replace_text_fails_when_only_split_matches_exist(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    split = slide.shapes.add_textbox(Emu(88 * PX), Emu(300 * PX), Emu(1104 * PX), Emu(62 * PX))
    split.text_frame.paragraphs[0].add_run().text = "赋"
    split.text_frame.paragraphs[0].add_run().text = "能团队"
    presentation.save(deck)

    code = pe.main(["replace-text", str(deck), "--old", "赋能", "--new", "帮助", "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "跨 run" in capsys.readouterr().err
    assert not out.exists()


def test_replace_text_refuses_to_overwrite_the_input(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "赋能业务")
    presentation.save(deck)

    code = pe.main(
        ["replace-text", str(deck), "--old", "赋能", "--new", "帮助", "--out", str(deck)]
    )

    assert code == pe.EXIT_ERROR
    assert "不改原文件" in capsys.readouterr().err
    assert titles(deck) == ["赋能业务"]


# --------------------------------------------------------------------------
# replace-image
# --------------------------------------------------------------------------


def test_replace_image_swaps_the_picture_and_keeps_its_box(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    add_text(slide.shapes, "标题")
    add_picture(slide.shapes, make_png(tmp_path / "old.png", (4, 2), "red"))
    presentation.save(deck)
    fresh = make_png(tmp_path / "new.png", (8, 6), "blue")

    assert (
        pe.main(
            [
                "replace-image",
                str(deck),
                "--page",
                "1",
                "--shape",
                "1",
                "--image",
                str(fresh),
                "--out",
                str(out),
            ]
        )
        == pe.EXIT_OK
    )

    picture = Presentation(str(out)).slides[0].shapes[1]
    assert picture.image.size == (8, 6)
    assert (picture.left, picture.top, picture.width, picture.height) == (
        Emu(88 * PX),
        Emu(300 * PX),
        Emu(336 * PX),
        Emu(260 * PX),
    )


def test_replace_image_reaches_pictures_inside_groups(tmp_path):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    group = slide.shapes.add_group_shape()
    add_picture(group.shapes, make_png(tmp_path / "old.png", (4, 2), "red"))
    presentation.save(deck)
    fresh = make_png(tmp_path / "new.png", (8, 6), "blue")

    code = pe.main(
        [
            "replace-image",
            str(deck),
            "--page",
            "1",
            "--shape",
            "0.0",
            "--image",
            str(fresh),
            "--out",
            str(out),
        ]
    )

    assert code == pe.EXIT_OK
    assert Presentation(str(out)).slides[0].shapes[0].shapes[0].image.size == (8, 6)


def test_replace_image_rejects_a_shape_that_is_not_a_picture(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_text(add_page(presentation).shapes, "标题")
    presentation.save(deck)
    fresh = make_png(tmp_path / "new.png", (8, 6), "blue")

    code = pe.main(
        [
            "replace-image",
            str(deck),
            "--page",
            "1",
            "--shape",
            "0",
            "--image",
            str(fresh),
            "--out",
            str(out),
        ]
    )

    assert code == pe.EXIT_ERROR
    assert "不是图片" in capsys.readouterr().err
    assert not out.exists()


def test_replace_image_reports_missing_image(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_picture(add_page(presentation).shapes, make_png(tmp_path / "old.png", (4, 2), "red"))
    presentation.save(deck)

    code = pe.main(
        [
            "replace-image",
            str(deck),
            "--page",
            "1",
            "--shape",
            "0",
            "--image",
            str(tmp_path / "nope.png"),
            "--out",
            str(out),
        ]
    )

    assert code == pe.EXIT_ERROR
    assert "找不到图片" in capsys.readouterr().err


# --------------------------------------------------------------------------
# delete / reorder
# --------------------------------------------------------------------------


def make_three_pages(path: Path) -> Path:
    presentation = new_deck()
    for name in ("一", "二", "三"):
        add_text(add_page(presentation, notes=f"第{name}页讲稿").shapes, name)
    presentation.save(path)
    return path


def notes_of(path: Path) -> list[str]:
    return [slide.notes_slide.notes_text_frame.text for slide in Presentation(str(path)).slides]


def test_delete_removes_the_named_pages_and_keeps_the_rest(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    assert (
        pe.main(["delete", str(deck), "--page", "3", "--page", "1", "--out", str(out)])
        == pe.EXIT_OK
    )

    assert titles(out) == ["二"]
    assert notes_of(out) == ["第二页讲稿"]
    assert titles(deck) == ["一", "二", "三"]


def test_delete_rejects_page_out_of_range(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    code = pe.main(["delete", str(deck), "--page", "2", "--page", "5", "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "没有第 5 页" in capsys.readouterr().err
    assert not out.exists()


def test_reorder_applies_the_new_order(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    assert pe.main(["reorder", str(deck), "--order", "3,1,2", "--out", str(out)]) == pe.EXIT_OK

    assert titles(out) == ["三", "一", "二"]
    assert notes_of(out) == ["第三页讲稿", "第一页讲稿", "第二页讲稿"]


def test_reorder_rejects_anything_but_a_full_permutation(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    code = pe.main(["reorder", str(deck), "--order", "1,2", "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "3 页各写一次" in capsys.readouterr().err
    assert not out.exists()


# --------------------------------------------------------------------------
# insert
# --------------------------------------------------------------------------


def make_source_page(path: Path, tmp_path: Path, canvas: tuple[int, int] = (1280, 720)) -> Path:
    presentation = new_deck()
    presentation.slide_width, presentation.slide_height = Emu(canvas[0] * PX), Emu(canvas[1] * PX)
    slide = add_page(presentation, notes="新页讲稿")
    add_text(slide.shapes, "新页")
    link = slide.shapes.add_textbox(Emu(88 * PX), Emu(200 * PX), Emu(400 * PX), Emu(40 * PX))
    run = link.text_frame.paragraphs[0].add_run()
    run.text = "链接"
    run.hyperlink.address = "https://example.com"
    add_picture(slide.shapes, make_png(tmp_path / "src.png", (4, 2), "red"))
    presentation.save(path)
    return path


def test_insert_puts_the_source_page_at_the_given_position(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    source = make_source_page(tmp_path / "new.pptx", tmp_path)
    out = tmp_path / "out.pptx"

    code = pe.main(["insert", str(deck), "--source", str(source), "--at", "2", "--out", str(out)])

    assert code == pe.EXIT_OK
    assert titles(out) == ["一", "新页", "二", "三"]
    assert notes_of(out) == ["第一页讲稿", "新页讲稿", "第二页讲稿", "第三页讲稿"]
    inserted = Presentation(str(out)).slides[1]
    assert (
        inserted.shapes[1].text_frame.paragraphs[0].runs[0].hyperlink.address
        == "https://example.com"
    )
    assert inserted.shapes[2].image.blob == (tmp_path / "src.png").read_bytes()
    assert titles(deck) == ["一", "二", "三"]


def test_insert_appends_when_no_position_is_given(tmp_path):
    deck = make_three_pages(tmp_path / "deck.pptx")
    source = make_source_page(tmp_path / "new.pptx", tmp_path)
    out = tmp_path / "out.pptx"

    assert pe.main(["insert", str(deck), "--source", str(source), "--out", str(out)]) == pe.EXIT_OK

    assert titles(out) == ["一", "二", "三", "新页"]


def test_insert_warns_when_the_source_canvas_differs(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    source = make_source_page(tmp_path / "new.pptx", tmp_path, canvas=(960, 720))
    out = tmp_path / "out.pptx"

    assert pe.main(["insert", str(deck), "--source", str(source), "--out", str(out)]) == pe.EXIT_OK

    assert "画布" in capsys.readouterr().out


def test_insert_rejects_a_source_with_more_than_one_page(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    code = pe.main(["insert", str(deck), "--source", str(deck), "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "只有一页" in capsys.readouterr().err
    assert not out.exists()


def test_insert_rejects_a_position_out_of_range(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    source = make_source_page(tmp_path / "new.pptx", tmp_path)
    out = tmp_path / "out.pptx"

    code = pe.main(["insert", str(deck), "--source", str(source), "--at", "5", "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "1 到 4" in capsys.readouterr().err
    assert not out.exists()


def test_insert_rejects_a_source_page_carrying_a_chart(tmp_path, capsys):
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE

    deck = make_three_pages(tmp_path / "deck.pptx")
    source = tmp_path / "chart.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    data = CategoryChartData()
    data.categories = ["A", "B"]
    data.add_series("系列", (1, 2))
    slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Emu(88 * PX),
        Emu(200 * PX),
        Emu(600 * PX),
        Emu(400 * PX),
        data,
    )
    presentation.save(source)
    out = tmp_path / "out.pptx"

    code = pe.main(["insert", str(deck), "--source", str(source), "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "图表" in capsys.readouterr().err
    assert not out.exists()


# --------------------------------------------------------------------------
# 出错时不动输入文件
# --------------------------------------------------------------------------


def test_dump_reports_a_file_that_is_not_a_pptx(tmp_path, capsys):
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(b"not a zip")

    assert pe.main(["dump", str(broken)]) == pe.EXIT_ERROR
    assert "打不开" in capsys.readouterr().err


def test_replace_text_rejects_an_empty_old_string(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    code = pe.main(["replace-text", str(deck), "--old", "", "--new", "x", "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "--old 不能为空" in capsys.readouterr().err
    assert not out.exists()


def test_replace_image_rejects_a_bad_shape_label(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_picture(add_page(presentation).shapes, make_png(tmp_path / "old.png", (4, 2), "red"))
    presentation.save(deck)
    fresh = make_png(tmp_path / "new.png", (8, 6), "blue")

    for label, message in (("a", "应是数字"), ("3", "没有形状"), ("0.0", "不是组合")):
        code = pe.main(
            [
                "replace-image",
                str(deck),
                "--page",
                "1",
                "--shape",
                label,
                "--image",
                str(fresh),
                "--out",
                str(out),
            ]
        )
        assert code == pe.EXIT_ERROR
        assert message in capsys.readouterr().err
    assert not out.exists()


def test_replace_image_reports_an_unreadable_image(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_picture(add_page(presentation).shapes, make_png(tmp_path / "old.png", (4, 2), "red"))
    presentation.save(deck)
    broken = tmp_path / "broken.png"
    broken.write_text("not an image")

    code = pe.main(
        [
            "replace-image",
            str(deck),
            "--page",
            "1",
            "--shape",
            "0",
            "--image",
            str(broken),
            "--out",
            str(out),
        ]
    )

    assert code == pe.EXIT_ERROR
    assert "图片不能用" in capsys.readouterr().err
    assert not out.exists()


def test_reorder_rejects_a_non_numeric_order(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    code = pe.main(["reorder", str(deck), "--order", "1,二,3", "--out", str(out)])

    assert code == pe.EXIT_ERROR
    assert "逗号分隔" in capsys.readouterr().err
    assert not out.exists()


def test_insert_drops_placeholders_from_the_target_layout(tmp_path):
    deck = make_three_pages(tmp_path / "deck.pptx")
    # 目标 deck 只剩「标题幻灯片」这一种版式，它自带两个占位符。
    presentation = Presentation(str(deck))
    layouts = presentation.slide_masters[0]._element.sldLayoutIdLst
    for layout_id in list(layouts)[1:]:
        layouts.remove(layout_id)
    presentation.save(deck)
    source = make_source_page(tmp_path / "new.pptx", tmp_path)
    out = tmp_path / "out.pptx"

    assert (
        pe.main(["insert", str(deck), "--source", str(source), "--at", "1", "--out", str(out)])
        == pe.EXIT_OK
    )

    inserted = Presentation(str(out)).slides[0]
    assert [shape.text_frame.text for shape in inserted.shapes if shape.has_text_frame] == [
        "新页",
        "链接",
    ]
    assert titles(out) == ["新页", "一", "二", "三"]


# --------------------------------------------------------------------------
# 评审后补的回归
# --------------------------------------------------------------------------


def set_xfrm(group, off, ext, ch_off, ch_ext) -> None:
    xfrm = group._element.grpSpPr.xfrm
    xfrm.off.x, xfrm.off.y = Emu(off[0] * PX), Emu(off[1] * PX)
    xfrm.ext.cx, xfrm.ext.cy = Emu(ext[0] * PX), Emu(ext[1] * PX)
    xfrm.chOff.x, xfrm.chOff.y = Emu(ch_off[0] * PX), Emu(ch_off[1] * PX)
    xfrm.chExt.cx, xfrm.chExt.cy = Emu(ch_ext[0] * PX), Emu(ch_ext[1] * PX)


def image_parts(path: Path) -> list:
    package = Presentation(str(path)).part.package
    return [part for part in package.iter_parts() if str(part.partname).startswith("/ppt/media/")]


def test_dump_reports_theme_colors_instead_of_crashing(tmp_path, capsys):
    from pptx.enum.dml import MSO_THEME_COLOR

    deck = tmp_path / "deck.pptx"
    presentation = new_deck()
    box = add_text(add_page(presentation).shapes, "标题")
    box.text_frame.paragraphs[0].runs[0].font.color.theme_color = MSO_THEME_COLOR.ACCENT_1
    presentation.save(deck)

    assert pe.main(["dump", str(deck)]) == pe.EXIT_OK

    assert "52px/700 主题色 ACCENT_1" in capsys.readouterr().out


def test_dump_maps_nested_group_children_through_both_transforms(tmp_path, capsys):
    deck = tmp_path / "deck.pptx"
    presentation = new_deck()
    slide = add_page(presentation)
    outer = slide.shapes.add_group_shape()
    inner = outer.shapes.add_group_shape()
    add_text(inner.shapes, "孙形状", left=250, top=220, width=100, height=50)
    # 外层：1280×720 的子空间缩成 640×360 放在 (100,100)；
    # 内层：400×200 的子空间缩成 200×100 放在 (200,200)。
    set_xfrm(outer, (100, 100), (640, 360), (0, 0), (1280, 720))
    set_xfrm(inner, (200, 200), (400, 200), (200, 200), (400, 200))
    presentation.save(deck)

    assert pe.main(["dump", str(deck)]) == pe.EXIT_OK

    out = without_ids(capsys.readouterr().out)
    assert "- [0] 组合 @100,100 640×360" in out
    assert "  - [0.0] 组合 @200,200 200×100" in out
    assert "    - [0.0.0] 文本框 @225,210 50×25" in out


def test_insert_refuses_to_overwrite_the_source(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    source = make_source_page(tmp_path / "new.pptx", tmp_path)

    code = pe.main(["insert", str(deck), "--source", str(source), "--out", str(source)])

    assert code == pe.EXIT_ERROR
    assert "不改源文件" in capsys.readouterr().err
    assert titles(source) == ["新页"]


def test_delete_counts_repeated_page_numbers_once(tmp_path, capsys):
    deck = make_three_pages(tmp_path / "deck.pptx")
    out = tmp_path / "out.pptx"

    assert (
        pe.main(["delete", str(deck), "--page", "2", "--page", "2", "--out", str(out)])
        == pe.EXIT_OK
    )

    assert "删掉 1 页，剩 2 页" in capsys.readouterr().out
    assert titles(out) == ["一", "三"]


def test_delete_drops_jump_links_to_the_deleted_page(tmp_path):
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml.ns import qn

    deck = make_three_pages(tmp_path / "deck.pptx")
    presentation = Presentation(str(deck))
    first, second = presentation.slides[0], presentation.slides[1]
    run = first.shapes[0].text_frame.paragraphs[0].runs[0]
    rel_id = first.part.relate_to(second.part, RT.SLIDE)
    run._r.get_or_add_rPr().append(
        run._r.makeelement(
            qn("a:hlinkClick"), {qn("r:id"): rel_id, "action": "ppaction://hlinksldjump"}
        )
    )
    presentation.save(deck)
    out = tmp_path / "out.pptx"

    assert pe.main(["delete", str(deck), "--page", "2", "--out", str(out)]) == pe.EXIT_OK

    with zipfile.ZipFile(out) as archive:
        slides = sorted(name for name in archive.namelist() if name.startswith("ppt/slides/slide"))
    assert slides == ["ppt/slides/slide1.xml", "ppt/slides/slide3.xml"]
    kept = Presentation(str(out)).slides[0].shapes[0].text_frame.paragraphs[0].runs[0]
    assert kept._r.xpath(".//a:hlinkClick") == []


def test_replace_image_drops_the_old_image_from_the_package(tmp_path):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    presentation = new_deck()
    add_picture(add_page(presentation).shapes, make_png(tmp_path / "old.png", (4, 2), "red"))
    presentation.save(deck)
    fresh = make_png(tmp_path / "new.png", (8, 6), "blue")

    assert (
        pe.main(
            [
                "replace-image",
                str(deck),
                "--page",
                "1",
                "--shape",
                "0",
                "--image",
                str(fresh),
                "--out",
                str(out),
            ]
        )
        == pe.EXIT_OK
    )

    assert [part.blob for part in image_parts(out)] == [fresh.read_bytes()]


def test_replace_image_keeps_an_old_image_still_used_by_another_shape(tmp_path):
    deck = tmp_path / "deck.pptx"
    out = tmp_path / "out.pptx"
    old = make_png(tmp_path / "old.png", (4, 2), "red")
    presentation = new_deck()
    slide = add_page(presentation)
    add_picture(slide.shapes, old)
    add_picture(slide.shapes, old, left=500)
    presentation.save(deck)
    fresh = make_png(tmp_path / "new.png", (8, 6), "blue")

    assert (
        pe.main(
            [
                "replace-image",
                str(deck),
                "--page",
                "1",
                "--shape",
                "0",
                "--image",
                str(fresh),
                "--out",
                str(out),
            ]
        )
        == pe.EXIT_OK
    )

    result = Presentation(str(out)).slides[0]
    assert result.shapes[0].image.blob == fresh.read_bytes()
    assert result.shapes[1].image.blob == old.read_bytes()
    assert len(image_parts(out)) == 2
