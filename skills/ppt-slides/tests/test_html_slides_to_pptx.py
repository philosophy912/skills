from __future__ import annotations

import base64
from pathlib import Path

import html_slides_to_pptx as h2p
import pytest

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

DECK_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:"Noto Sans CJK SC",sans-serif}
.title{position:absolute;left:88px;top:104px;width:1104px;font-size:52px;font-weight:700;color:#12372A}
.card{position:absolute;left:88px;top:300px;width:336px;height:260px;background:#FFFFFF;border:2px solid #12372A;border-radius:20px}
.card h2{position:absolute;left:32px;top:28px;width:272px;font-size:28px;color:#12372A}
"""


def write_draft(
    tmp_path: Path,
    content: str = "",
    attrs: str = "",
    css: str = DECK_CSS,
    name: str = "slide.html",
) -> Path:
    draft = tmp_path / name
    draft.write_text(
        f'<!doctype html><html><head><meta charset="utf-8">'
        f"<style>{css}</style></head><body {attrs}>{content}</body></html>",
        encoding="utf-8",
    )
    return draft


def shapes_of(path: Path):
    from pptx import Presentation

    presentation = Presentation(str(path))
    return presentation.slides[0].shapes


# --------------------------------------------------------------------------
# 取值
# --------------------------------------------------------------------------


def test_parse_css_handles_comments_and_multiple_selectors():
    rules = h2p.parse_css("/* 注释 */ .a, .b { color: #fff; font-size: 20px }")
    assert len(rules) == 2
    assert rules[0][1]["color"] == "#fff"
    assert rules[1][1]["font-size"] == "20px"


def test_normalize_color_variants():
    assert h2p._normalize_color("#abc") == "AABBCC"
    assert h2p._normalize_color("#12372A") == "12372A"
    assert h2p._normalize_color("rgb(1, 2, 3)") == "010203"
    assert h2p._normalize_color("black") == "000000"
    assert h2p._normalize_color("transparent") is None
    with pytest.raises(h2p.DraftError):
        h2p._normalize_color("#12345")
    with pytest.raises(h2p.DraftError):
        h2p._normalize_color("chartreuse")


def test_px_units():
    assert h2p._px("10px") == 10
    assert h2p._px("12") == 12
    assert h2p._px(None, 5) == 5
    with pytest.raises(h2p.DraftError, match="只支持 px"):
        h2p._px("50%")


def test_split_border():
    assert h2p._split_border("2px solid #12372A") == (2.0, "12372A")
    assert h2p._split_border("none") == (0.0, None)
    width, color = h2p._split_border("1px dashed black")
    assert width == 1.0
    assert color == "000000"


def test_font_names_picks_cjk_for_ea():
    latin, ea = h2p._font_names('Inter, "Noto Sans CJK SC"')
    assert latin == "Inter"
    assert ea == "Noto Sans CJK SC"
    latin, ea = h2p._font_names("sans-serif")
    assert latin == "Arial"
    assert ea == "Noto Sans CJK SC"
    latin, ea = h2p._font_names("")
    assert ea == "Noto Sans CJK SC"


def test_box_sides_shorthand():
    style = {"margin": "1px 2px 3px 4px"}
    assert h2p._box_sides(style, "margin") == {
        "top": 1.0,
        "right": 2.0,
        "bottom": 3.0,
        "left": 4.0,
    }
    style = {"padding": "5px"}
    assert h2p._box_sides(style, "padding")["left"] == 5.0
    style = {"padding-left": "7px", "padding": "5px"}
    assert h2p._box_sides(style, "padding")["left"] == 7.0


def test_line_spacing():
    assert h2p._line_spacing({"line-height": "1.5"}, 20) == 1.5
    assert h2p._line_spacing({"line-height": "30px"}, 20) == 1.5
    assert h2p._line_spacing({}, 20) is None
    assert h2p._line_spacing({"line-height": "normal"}, 20) is None


# --------------------------------------------------------------------------
# 解析草稿
# --------------------------------------------------------------------------


def test_parse_draft_reads_body_notes_and_styles(tmp_path):
    draft = write_draft(tmp_path, attrs='data-notes="这一页讲什么"')
    boxes, notes = h2p.parse_draft(draft)
    assert notes == "这一页讲什么"
    assert boxes == []


def test_parse_draft_places_title_and_card(tmp_path):
    draft = write_draft(
        tmp_path,
        '<h1 class="title">先渲染，再写 pptx</h1><div class="card"><h2>看得见</h2></div>',
    )
    boxes, _ = h2p.parse_draft(draft)
    kinds = [box.kind for box in boxes]
    assert kinds == ["text", "shape", "text"]
    assert boxes[0].left == 88
    assert boxes[0].top == 104
    assert boxes[1].width == 336
    # 子元素坐标相对带边框的父容器：88 + 2 边框 + 32
    assert boxes[2].left == 122
    assert boxes[2].top == 330


def test_inline_style_overrides_class(tmp_path):
    draft = write_draft(tmp_path, '<h1 class="title" style="left:200px">标题</h1>')
    boxes, _ = h2p.parse_draft(draft)
    assert boxes[0].left == 200


def test_external_stylesheet_is_loaded(tmp_path):
    (tmp_path / "deck.css").write_text(DECK_CSS, encoding="utf-8")
    draft = tmp_path / "slide.html"
    draft.write_text(
        '<!doctype html><html><head><meta charset="utf-8">'
        '<link rel="stylesheet" href="deck.css"></head>'
        '<body><h1 class="title">标题</h1></body></html>',
        encoding="utf-8",
    )
    boxes, _ = h2p.parse_draft(draft)
    assert boxes[0].left == 88


def test_missing_stylesheet_is_reported(tmp_path):
    draft = tmp_path / "slide.html"
    draft.write_text(
        '<!doctype html><html><head><link rel="stylesheet" href="nope.css"></head>'
        "<body></body></html>",
        encoding="utf-8",
    )
    with pytest.raises(h2p.DraftError, match="样式表不存在"):
        h2p.parse_draft(draft)


def test_flex_layout_is_rejected(tmp_path):
    draft = write_draft(tmp_path, '<div style="position:absolute;left:0;top:0;display:flex"></div>')
    with pytest.raises(h2p.DraftError, match="不支持的 display"):
        h2p.parse_draft(draft)


def test_transform_is_rejected(tmp_path):
    draft = write_draft(
        tmp_path, '<div style="position:absolute;left:0;top:0;transform:rotate(5deg)"></div>'
    )
    with pytest.raises(h2p.DraftError, match="不支持的 transform"):
        h2p.parse_draft(draft)


def test_text_without_absolute_position_is_rejected(tmp_path):
    draft = write_draft(tmp_path, "<p>没有定位的文字</p>")
    with pytest.raises(h2p.DraftError, match="position:absolute"):
        h2p.parse_draft(draft)


def test_shape_without_height_is_rejected(tmp_path):
    draft = write_draft(
        tmp_path, '<div style="position:absolute;left:0;top:0;width:100px;background:#fff"></div>'
    )
    with pytest.raises(h2p.DraftError, match="必须写 height"):
        h2p.parse_draft(draft)


def test_missing_image_is_reported(tmp_path):
    draft = write_draft(
        tmp_path,
        '<img src="nope.png" style="position:absolute;left:0;top:0;width:100px">',
    )
    with pytest.raises(h2p.DraftError, match="图片不存在"):
        h2p.parse_draft(draft)


def test_image_without_width_is_rejected(tmp_path):
    (tmp_path / "fig.png").write_bytes(b"fake")
    draft = write_draft(tmp_path, '<img src="fig.png" style="position:absolute;left:0;top:0">')
    with pytest.raises(h2p.DraftError, match="必须写宽度"):
        h2p.parse_draft(draft)


def test_image_is_placed(tmp_path):
    (tmp_path / "fig.png").write_bytes(b"fake")
    draft = write_draft(
        tmp_path,
        '<img src="fig.png" style="position:absolute;left:40px;top:50px;width:100px;height:60px">',
    )
    boxes, _ = h2p.parse_draft(draft)
    assert boxes[0].kind == "image"
    assert boxes[0].left == 40
    assert boxes[0].height == 60


def test_wrapper_without_position_is_passed_through(tmp_path):
    draft = write_draft(tmp_path, '<section><h1 class="title">标题</h1></section>')
    boxes, _ = h2p.parse_draft(draft)
    assert boxes[0].left == 88


def test_margin_offsets_position(tmp_path):
    draft = write_draft(
        tmp_path,
        '<h1 class="title" style="margin-left:10px;margin-top:5px">标题</h1>',
    )
    boxes, _ = h2p.parse_draft(draft)
    assert boxes[0].left == 98
    assert boxes[0].top == 109


# --------------------------------------------------------------------------
# 生成 pptx
# --------------------------------------------------------------------------


def test_build_deck_creates_editable_shapes(tmp_path):
    draft = write_draft(
        tmp_path,
        '<h1 class="title">先渲染，再写 pptx</h1><div class="card"><h2>看得见</h2></div>',
        attrs='data-notes="讲稿在这"',
        name="slide-01.html",
    )
    out = tmp_path / "deck.pptx"
    h2p.build_deck([draft], {}, out)

    from pptx import Presentation

    presentation = Presentation(str(out))
    assert presentation.slide_width == 12192000
    slide = presentation.slides[0]
    assert len(slide.shapes) == 3
    texts = [s.text_frame.text for s in slide.shapes if s.has_text_frame]
    assert "先渲染，再写 pptx" in texts
    assert "看得见" in texts
    assert slide.notes_slide.notes_text_frame.text == "讲稿在这"


def test_build_deck_fallback_page_uses_image(tmp_path):
    draft = write_draft(tmp_path, '<h1 class="title">标题</h1>', name="slide-01.html")
    figure = tmp_path / "page.png"
    figure.write_bytes(PNG_1X1)
    out = tmp_path / "deck.pptx"
    h2p.build_deck([draft], {1: figure}, out)

    from pptx import Presentation

    slide = Presentation(str(out)).slides[0]
    assert len(slide.shapes) == 1
    assert slide.shapes[0].shape_type == 13  # PICTURE


def test_parse_fallbacks():
    assert h2p.parse_fallbacks(["03=a.png"]) == {3: Path("a.png")}
    with pytest.raises(h2p.DraftError, match="--fallback"):
        h2p.parse_fallbacks(["oops"])


def test_main_writes_deck(tmp_path, capsys):
    draft = write_draft(tmp_path, '<h1 class="title">标题</h1>', name="slide-01.html")
    out = tmp_path / "deck.pptx"
    code = h2p.main([str(draft), "--out", str(out)])
    assert code == h2p.EXIT_OK
    assert out.is_file()
    assert str(out.resolve()) in capsys.readouterr().out


def test_main_reports_draft_error(tmp_path, capsys):
    draft = write_draft(tmp_path, "<p>没有定位</p>", name="slide-01.html")
    code = h2p.main([str(draft), "--out", str(tmp_path / "deck.pptx")])
    assert code == h2p.EXIT_ERROR
    assert "转换失败" in capsys.readouterr().err


def test_run_font_gets_chinese_typeface(tmp_path):
    draft = write_draft(tmp_path, '<h1 class="title">标题</h1>', name="slide-01.html")
    out = tmp_path / "deck.pptx"
    h2p.build_deck([draft], {}, out)

    from pptx import Presentation
    from pptx.oxml.ns import qn

    slide = Presentation(str(out)).slides[0]
    run = slide.shapes[0].text_frame.paragraphs[0].runs[0]
    assert run.font.name == "Noto Sans CJK SC"
    assert run.font._rPr.find(qn("a:ea")).get("typeface") == "Noto Sans CJK SC"
    assert run.font.size.pt == 39


# --------------------------------------------------------------------------
# 细节分支
# --------------------------------------------------------------------------


def test_inline_emphasis_keeps_bold_and_italic(tmp_path):
    draft = write_draft(
        tmp_path,
        '<h1 class="title">重点<strong>加粗</strong>和<em>斜体</em></h1>',
    )
    boxes, _ = h2p.parse_draft(draft)
    runs = boxes[0].runs
    assert any(run.bold and "加粗" in run.text for run in runs)
    assert any(run.italic and "斜体" in run.text for run in runs)


def test_gradient_background_is_rejected(tmp_path):
    draft = write_draft(
        tmp_path,
        '<div style="position:absolute;left:0;top:0;width:10px;height:10px;'
        'background:linear-gradient(#fff,#000)"></div>',
    )
    with pytest.raises(h2p.DraftError, match="只支持纯色"):
        h2p.parse_draft(draft)


def test_box_sides_two_and_three_values():
    sides = h2p._box_sides({"margin": "1px 2px"}, "margin")
    assert sides == {"top": 1.0, "right": 2.0, "bottom": 1.0, "left": 2.0}
    sides = h2p._box_sides({"padding": "1px 2px 3px"}, "padding")
    assert sides == {"top": 1.0, "right": 2.0, "bottom": 3.0, "left": 2.0}


def test_line_spacing_invalid_returns_none():
    assert h2p._line_spacing({"line-height": "loose"}, 20) is None


def test_split_border_ignores_unknown_words():
    width, color = h2p._split_border("thick solid #112233")
    assert width == 0.0
    assert color == "112233"


def test_px_empty_string_uses_default():
    assert h2p._px("", 7) == 7


def test_selector_without_name_is_ignored():
    rules = h2p.parse_css(", .a { color: #fff }")
    assert rules == [(".a", {"color": "#fff"})]


def test_descendant_selector_needs_matching_ancestor(tmp_path):
    draft = write_draft(
        tmp_path,
        '<section><h1 class="title">标题</h1></section>',
        css=DECK_CSS + ".card h1 { position:absolute; left:10px; top:10px }",
    )
    boxes, _ = h2p.parse_draft(draft)
    assert boxes[0].left == 88  # .card h1 没匹配上，用的还是 .title


def test_shape_with_text_puts_text_in_shape(tmp_path):
    draft = write_draft(
        tmp_path,
        '<div style="position:absolute;left:10px;top:20px;width:200px;height:80px;'
        'background:#eeeeee;text-align:center;line-height:1.4">框里的字</div>',
    )
    out = tmp_path / "deck.pptx"
    h2p.build_deck([draft], {}, out)

    from pptx import Presentation
    from pptx.enum.text import PP_ALIGN

    slide = Presentation(str(out)).slides[0]
    assert len(slide.shapes) == 1
    frame = slide.shapes[0].text_frame
    assert frame.text == "框里的字"
    assert frame.paragraphs[0].alignment == PP_ALIGN.CENTER
    assert frame.paragraphs[0].line_spacing == 1.4


def test_image_is_embedded(tmp_path):
    figure = tmp_path / "fig.png"
    figure.write_bytes(PNG_1X1)
    draft = write_draft(
        tmp_path,
        '<img src="fig.png" style="position:absolute;left:40px;top:50px;width:100px;height:60px">',
    )
    out = tmp_path / "deck.pptx"
    h2p.build_deck([draft], {}, out)

    from pptx import Presentation

    slide = Presentation(str(out)).slides[0]
    assert slide.shapes[0].shape_type == 13
    assert slide.shapes[0].width == 100 * 9525


def test_main_with_fallback_option(tmp_path, capsys):
    draft = write_draft(tmp_path, '<h1 class="title">标题</h1>', name="slide-01.html")
    figure = tmp_path / "page.png"
    figure.write_bytes(PNG_1X1)
    out = tmp_path / "deck.pptx"
    code = h2p.main([str(draft), "--out", str(out), "--fallback", f"1={figure}"])
    assert code == h2p.EXIT_OK
    assert out.is_file()


def test_main_reports_os_error(tmp_path, capsys, monkeypatch):
    draft = write_draft(tmp_path, '<h1 class="title">标题</h1>', name="slide-01.html")

    def boom(*args, **kwargs):
        raise OSError("磁盘满了")

    monkeypatch.setattr(h2p, "build_deck", boom)
    code = h2p.main([str(draft), "--out", str(tmp_path / "deck.pptx")])
    assert code == h2p.EXIT_ERROR
    assert "磁盘满了" in capsys.readouterr().err


def test_shape_without_fill_or_border_uses_transparent(tmp_path):
    draft = write_draft(
        tmp_path,
        '<div style="position:absolute;left:0;top:0;width:100px;height:50px"></div>',
    )
    boxes, _ = h2p.parse_draft(draft)
    assert boxes == []
