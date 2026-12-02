#!/usr/bin/env python3
"""把绝对定位的 HTML 草稿页转成原生可编辑的 pptx 页。

草稿是一套受限的 HTML：一页一个文件，画布固定 1280×720，元素全部绝对定位，
只用矩形、文字、图片三种视觉元素。本脚本按同一套坐标把草稿翻译成 pptx 形状，
翻译不出来的地方直接报错——宁可让草稿改到能翻，也不悄悄交付一份对不上的稿子。

转换规则：
    1px = 1/96 inch，字号 px × 0.75 = pt
    定位：left/top 相对最近的定位祖先（没有就是画布）
    容器 div 的内边距写成 pptx 文本框的内缩，文字位置与浏览器一致
    「讲」写在 body 的 data-notes 里，进演讲者注释，不印在页面上
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

CANVAS_W = 1280
CANVAS_H = 720
EMU_PER_PX = 9525  # 914400 EMU/inch ÷ 96 px/inch

EXIT_OK = 0
EXIT_ERROR = 1

VOID_TAGS = {"br", "img", "meta", "link", "hr", "input"}
TEXT_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "span", "blockquote"}
INLINE_TAGS = {"strong", "b", "em", "i", "u", "span", "small", "code"}
BOX_TAGS = {"div", "section", "article"}

# 这些属性一旦出现，浏览器和 pptx 的画法就对不上，直接报错让草稿改。
UNSUPPORTED_PROPS = {
    "display": {"flex", "grid", "inline-flex", "inline-grid"},
    "position": {"fixed", "sticky", "relative"},
    "float": {"left", "right"},
    "transform": None,
    "box-shadow": None,
    "text-shadow": None,
    "background-image": None,
    "filter": None,
    "opacity": None,
}

DEFAULT_FONT_SIZE = {"h1": 48, "h2": 36, "h3": 30, "h4": 26, "h5": 24, "h6": 24}
DEFAULT_FONT_SIZE.update(dict.fromkeys(("p", "li", "span", "blockquote", "div"), 24))

# 这些属性在 CSS 里是继承的：父级写了，子级没写就跟着走。
INHERITED_PROPS = ("font-family", "color", "text-align", "line-height")

EA_HINTS = (
    "cjk",
    "pingfang",
    "hiragino",
    "heiti",
    "songti",
    "yuanti",
    "yahei",
    "simhei",
    "simsun",
    "source han",
    "jhenghei",
    "苹方",
    "黑体",
    "宋体",
    "楷体",
)

GENERIC_FONTS = {
    "sans-serif": ("Arial", "Noto Sans CJK SC"),
    "serif": ("Times New Roman", "Songti SC"),
    "monospace": ("Courier New", "Noto Sans Mono CJK SC"),
}


class DraftError(RuntimeError):
    """草稿写成了 pptx 表达不了的样子。"""


@dataclass
class Run:
    """一段文字。"""

    text: str
    bold: bool = False
    italic: bool = False
    color: str | None = None
    size: float | None = None


@dataclass
class Node:
    """HTML 节点。"""

    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    content: list = field(default_factory=list)  # 依次是 Node 或 str
    style: dict[str, str] = field(default_factory=dict)


@dataclass
class Box:
    """一个要画到页面上的东西。"""

    kind: str  # "shape" | "text" | "image"
    left: float
    top: float
    width: float
    height: float
    runs: list[Run] = field(default_factory=list)
    style: dict[str, str] = field(default_factory=dict)
    align: str = "left"
    line_spacing: float | None = None
    src: str | None = None
    notes: str = ""


# --------------------------------------------------------------------------
# 解析
# --------------------------------------------------------------------------


class _TreeBuilder(HTMLParser):
    """把 HTML 变成节点树，顺带收走 <style> 里的 CSS。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack: list[Node] = [self.root]
        self.css_chunks: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs})
        self.stack[-1].content.append(node)
        if tag == "style":
            self._in_style = True
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs})
        self.stack[-1].content.append(node)

    def handle_endtag(self, tag):
        if tag == "style":
            self._in_style = False
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self._in_style:
            self.css_chunks.append(data)
        self.stack[-1].content.append(data)


def parse_css(text: str) -> list[tuple[str, dict[str, str]]]:
    """解析 <style> 内容，支持 tag、.class、tag.class 三种选择器。"""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    rules: list[tuple[str, dict[str, str]]] = []
    for selector_block in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
        selectors, body = selector_block
        declarations = {}
        for item in body.split(";"):
            if ":" not in item:
                continue
            prop, _, value = item.partition(":")
            declarations[prop.strip().lower()] = value.strip()
        for selector in selectors.split(","):
            name = selector.strip()
            if name:
                rules.append((name, declarations))
    return rules


def _match_compound(compound: str, node: Node) -> bool:
    """匹配一个简单选择器：tag、.class 或 tag.class。"""
    if "." in compound:
        tag, _, cls = compound.partition(".")
        if tag and node.tag != tag:
            return False
        return cls in node.attrs.get("class", "").split()
    return compound == node.tag


def _selector_matches(selector: str, node: Node, ancestors: list[Node]) -> bool:
    """匹配选择器，支持后代写法（.card h2）。"""
    parts = selector.split()
    if not parts:
        return False
    if not _match_compound(parts[-1], node):
        return False
    nearest = list(reversed(ancestors))
    for index, part in enumerate(parts[:-1]):
        if index >= len(nearest) or not _match_compound(part, nearest[index]):
            return False
    return True


def compute_style(
    node: Node, rules: list[tuple[str, dict[str, str]]], ancestors: list[Node]
) -> dict[str, str]:
    """按 标签规则 → class 规则 → 内联样式 的顺序算出最终样式。"""
    style: dict[str, str] = {}
    for selector, declarations in rules:
        if _selector_matches(selector, node, ancestors):
            style.update(declarations)
    for item in node.attrs.get("style", "").split(";"):
        if ":" not in item:
            continue
        prop, _, value = item.partition(":")
        style[prop.strip().lower()] = value.strip()
    return style


def _check_supported(node: Node, style: dict[str, str], where: str) -> None:
    for prop, banned in UNSUPPORTED_PROPS.items():
        value = style.get(prop, "")
        if not value:
            continue
        if banned is None or value.strip().lower() in banned:
            raise DraftError(
                f"{where}：<{node.tag}> 用了不支持的 {prop}: {value}。"
                f"草稿只用绝对定位的矩形、文字、图片。"
            )


# --------------------------------------------------------------------------
# 取值
# --------------------------------------------------------------------------


def _px(value: str | None, default: float | None = None) -> float | None:
    """把 px 长度读成数字；单位不对就报错。"""
    if value is None:
        return default
    value = value.strip()
    if not value:
        return default
    if value.endswith("px"):
        return float(value[:-2])
    if value.isdigit() or (value.startswith("-") and value[1:].isdigit()):
        return float(value)
    raise DraftError(f"长度单位只支持 px，收到 {value}")


def _normalize_color(value: str) -> str | None:
    """把颜色统一成 RRGGBB。"""
    value = value.strip().lower()
    if not value or value == "transparent":
        return None
    if value.startswith("#"):
        digits = value[1:]
        if len(digits) == 3:
            digits = "".join(ch * 2 for ch in digits)
        if len(digits) != 6:
            raise DraftError(f"颜色写法不对：{value}")
        return digits.upper()
    match = re.match(r"rgba?\(([^)]+)\)", value)
    if match:
        parts = [p.strip() for p in match.group(1).split(",")][:3]
        return "".join(f"{int(float(p)):02X}" for p in parts)
    named = {
        "black": "000000",
        "white": "FFFFFF",
        "red": "FF0000",
        "green": "008000",
        "blue": "0000FF",
        "gray": "808080",
        "grey": "808080",
        "silver": "C0C0C0",
        "navy": "000080",
        "teal": "008080",
    }
    if value in named:
        return named[value]
    raise DraftError(f"认不出的颜色：{value}")


def _box_sides(style: dict[str, str], prefix: str) -> dict[str, float]:
    """读 margin/padding 的四边值，长写法优先，简写法按 CSS 规则拆。"""
    order = ("top", "right", "bottom", "left")
    sides: dict[str, float] = {}
    for side in order:
        value = style.get(f"{prefix}-{side}")
        if value is None:
            continue
        sides[side] = _px(value, 0.0) or 0.0
    shorthand = style.get(prefix)
    if shorthand:
        parts = shorthand.split()
        if len(parts) == 1:
            values = [parts[0]] * 4
        elif len(parts) == 2:
            values = [parts[0], parts[1], parts[0], parts[1]]
        elif len(parts) == 3:
            values = [parts[0], parts[1], parts[2], parts[1]]
        else:
            values = parts[:4]
        for side, value in zip(order, values, strict=False):
            sides.setdefault(side, _px(value, 0.0) or 0.0)
    return {side: sides.get(side, 0.0) for side in order}


def _background_color(style: dict[str, str]) -> str | None:
    """读底色，background 简写和 background-color 都认。"""
    value = style.get("background-color") or style.get("background") or ""
    if not value.strip():
        return None
    if "gradient" in value or "url(" in value:
        raise DraftError(f"底色只支持纯色，收到 {value}")
    return _normalize_color(value)


def _split_border(value: str) -> tuple[float, str | None]:
    """把 border 简写拆成 (线宽 px, 颜色)。"""
    parts = value.split()
    width = 0.0
    color = None
    for part in parts:
        if part.lower() in {"none", "hidden"}:
            return 0.0, None
        if part.lower() in {"solid", "dashed", "dotted", "double"}:
            continue
        if part.startswith("#") or part.startswith("rgb") or part in {"black", "white"}:
            color = _normalize_color(part)
            continue
        try:
            width = float(part[:-2]) if part.endswith("px") else float(part)
        except ValueError:
            continue
    return width, color


def _font_names(font_family: str) -> tuple[str, str]:
    """把 CSS font-family 列表拆成 (西文, 中文)。"""
    names = [n.strip().strip("\"'") for n in font_family.split(",") if n.strip()]
    generic = [n for n in names if n.lower() in GENERIC_FONTS]
    names = [n for n in names if n.lower() not in GENERIC_FONTS]
    if not names and generic:
        return GENERIC_FONTS[generic[0].lower()]
    if not names:
        return GENERIC_FONTS["sans-serif"]
    ea = next((n for n in names if any(hint in n.lower() for hint in EA_HINTS)), None)
    latin = next((n for n in names if n is not ea), names[0])
    return latin, ea or latin


def _line_spacing(style: dict[str, str], font_size: float) -> float | None:
    value = style.get("line-height", "").strip()
    if not value or value.lower() == "normal":
        return None
    try:
        if value.endswith("px"):
            return float(value[:-2]) / font_size
        return float(value)
    except ValueError:
        return None


def _collect_runs(node: Node, style: dict[str, str]) -> list[Run]:
    """收集一个元素里的文字，保留 strong/em 的强调。"""
    runs: list[Run] = []
    for item in node.content:
        if isinstance(item, str):
            text = re.sub(r"\s+", " ", item)
            if text.strip() or (runs and not text):
                runs.append(
                    Run(text=text, color=_normalize_color(style.get("color", "") or "") or None)
                )
            continue
        if item.tag not in INLINE_TAGS:
            continue
        if "position:absolute" in item.attrs.get("style", "").replace(" ", ""):
            continue
        inner = _collect_runs(item, style)
        for run in inner:
            if item.tag in {"strong", "b"}:
                run.bold = True
            if item.tag in {"em", "i"}:
                run.italic = True
        runs.extend(inner)
    return runs


# --------------------------------------------------------------------------
# 排版
# --------------------------------------------------------------------------


def _element_boxes(
    node: Node,
    rules: list[tuple[str, dict[str, str]]],
    origin: tuple[float, float],
    outdir: Path,
    where: str,
    boxes: list[Box],
    ancestors: list[Node],
    inherited: dict[str, str],
    inherited_size: float | None,
) -> None:
    """把节点树里该画的东西收集成 Box 列表。"""
    for child in node.content:
        if not isinstance(child, Node):
            continue
        if child.tag in {"style", "script", "head", "meta", "title", "link"}:
            continue
        style = compute_style(child, rules, ancestors)
        _check_supported(child, style, where)
        if child.tag in INLINE_TAGS and style.get("position", "").strip().lower() != "absolute":
            # 行内强调由父元素的文字收集处理，不单独占位。
            continue
        for prop in INHERITED_PROPS:
            if prop not in style and prop in inherited:
                style[prop] = inherited[prop]

        child_inherited = dict(inherited)
        for prop in INHERITED_PROPS:
            if prop in style:
                child_inherited[prop] = style[prop]
        explicit_size = _px(style.get("font-size"))
        child_size = explicit_size if explicit_size is not None else inherited_size

        positioned = style.get("position", "").strip().lower() == "absolute"
        left = _px(style.get("left"), 0.0) or 0.0
        top = _px(style.get("top"), 0.0) or 0.0
        margins = _box_sides(style, "margin")
        width = _px(style.get("width"))
        height = _px(style.get("height"))
        font_size = explicit_size or child_size or DEFAULT_FONT_SIZE.get(child.tag, 24)

        if child.tag == "img":
            if not positioned:
                raise DraftError(f"{where}：<img> 没有绝对定位")
            src = child.attrs.get("src", "")
            image = (outdir / src).resolve() if not Path(src).is_absolute() else Path(src)
            if not image.is_file():
                raise DraftError(f"{where}：图片不存在 {src}")
            if width is None:
                raise DraftError(f"{where}：<img> 必须写宽度")
            boxes.append(
                Box(
                    kind="image",
                    left=origin[0] + left + margins["left"],
                    top=origin[1] + top + margins["top"],
                    width=width,
                    height=height or width,
                    src=str(image),
                )
            )
            continue

        runs = _collect_runs(child, style)
        background = _background_color(style)
        border_width, border_color = _split_border(style.get("border", "") or "")

        draws = bool([run for run in runs if run.text.strip()]) or background or border_color
        if draws and not positioned:
            raise DraftError(
                f"{where}：<{child.tag}> 有字或有底色，却没写 position:absolute。"
                f"每个要显示的元素都要绝对定位。"
            )
        if not positioned:
            # 纯容器：坐标往下传，自己不画。
            _element_boxes(
                child,
                rules,
                origin,
                outdir,
                where,
                boxes,
                ancestors + [child],
                child_inherited,
                child_size,
            )
            continue

        if width is None:
            width = max(CANVAS_W - origin[0] - left, 100.0)
        abs_left = origin[0] + left + margins["left"]
        abs_top = origin[1] + top + margins["top"]

        if background or border_color:
            if height is None:
                raise DraftError(f"{where}：带底色的 <{child.tag}> 必须写 height")
            boxes.append(
                Box(
                    kind="shape",
                    left=abs_left,
                    top=abs_top,
                    width=width,
                    height=height,
                    style=style,
                    runs=runs,
                    align=style.get("text-align", "left").strip().lower(),
                    line_spacing=_line_spacing(style, font_size),
                )
            )
        elif runs:
            boxes.append(
                Box(
                    kind="text",
                    left=abs_left,
                    top=abs_top,
                    width=width,
                    height=max(height or 0.0, CANVAS_H - abs_top),
                    style=style,
                    runs=runs,
                    align=style.get("text-align", "left").strip().lower(),
                    line_spacing=_line_spacing(style, font_size),
                )
            )

        _element_boxes(
            child,
            rules,
            (abs_left + border_width, abs_top + border_width),
            outdir,
            where,
            boxes,
            ancestors + [child],
            child_inherited,
            child_size,
        )


def _find_body(node: Node) -> Node | None:
    """在子树里找 <body>，找不到返回 None。"""
    for item in node.content:
        if isinstance(item, Node):
            if item.tag == "body":
                return item
            found = _find_body(item)
            if found is not None:
                return found
    return None


def _collect_css(node: Node, base_dir: Path, rules: list[tuple[str, dict[str, str]]]) -> None:
    """收 CSS：<style> 块和 <link rel="stylesheet"> 都要读。"""
    for item in node.content:
        if not isinstance(item, Node):
            continue
        if item.tag == "style":
            rules.extend(parse_css("".join(n for n in item.content if isinstance(n, str))))
        elif item.tag == "link" and "stylesheet" in item.attrs.get("rel", "").lower():
            href = item.attrs.get("href", "").strip()
            if not href:
                continue
            path = Path(href)
            path = path if path.is_absolute() else base_dir / path
            if not path.is_file():
                raise DraftError(f"样式表不存在：{href}")
            rules.extend(parse_css(path.read_text(encoding="utf-8")))
        _collect_css(item, base_dir, rules)


def parse_draft(path: Path) -> tuple[list[Box], str]:
    """读一个草稿文件，返回要画的元素和讲稿。"""
    text = path.read_text(encoding="utf-8")
    builder = _TreeBuilder()
    builder.feed(text)
    rules: list[tuple[str, dict[str, str]]] = []
    _collect_css(builder.root, path.parent, rules)

    body = _find_body(builder.root) or builder.root
    notes = ""
    if body.tag == "body":
        notes = body.attrs.get("data-notes", "")

    body_style = compute_style(body, rules, [])
    inherited = {prop: body_style[prop] for prop in INHERITED_PROPS if prop in body_style}
    body_size = _px(body_style.get("font-size"))

    boxes: list[Box] = []
    _element_boxes(
        body,
        rules,
        (0.0, 0.0),
        path.parent,
        path.name,
        boxes,
        [],
        inherited,
        body_size,
    )
    return boxes, notes


# --------------------------------------------------------------------------
# 写 pptx
# --------------------------------------------------------------------------


def _set_ea_font(run, typeface: str) -> None:
    """给 run 补一个 <a:ea>，否则中文会掉回默认字体。"""
    rpr = run.font._rPr
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        from pptx.oxml.xmlchemy import OxmlElement

        ea = OxmlElement("a:ea")
        rpr.insert_element_before(ea, "a:cs", "a:sym", "a:hlinkClick", "a:hlinkMouseOver")
    ea.set("typeface", typeface)


def _apply_runs(paragraph, runs: list[Run], style: dict[str, str], default_size: float) -> None:
    """把文字写进一个段落。"""
    latin, ea = _font_names(style.get("font-family", "") or "")
    align = style.get("text-align", "left").strip().lower()
    paragraph.alignment = {
        "left": PP_ALIGN.LEFT,
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
        "justify": PP_ALIGN.JUSTIFY,
    }.get(align, PP_ALIGN.LEFT)
    for item in runs:
        run = paragraph.add_run()
        run.text = item.text
        size = item.size or default_size
        run.font.size = Pt(size * 0.75)
        run.font.bold = item.bold or style.get("font-weight", "").strip() in {
            "600",
            "700",
            "800",
            "900",
            "bold",
        }
        run.font.italic = item.italic
        run.font.name = latin
        _set_ea_font(run, ea)
        color = item.color or _normalize_color(style.get("color", "") or "")
        if color:
            run.font.color.rgb = RGBColor.from_string(color)


def _add_shape(slide, box: Box) -> None:
    style = box.style
    background = _background_color(style)
    border_width, border_color = _split_border(style.get("border", "") or "")
    radius = _px(style.get("border-radius"), 0.0) or 0.0

    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type,
        Emu(int(box.left * EMU_PER_PX)),
        Emu(int(box.top * EMU_PER_PX)),
        Emu(int(box.width * EMU_PER_PX)),
        Emu(int(box.height * EMU_PER_PX)),
    )
    shape.shadow.inherit = False
    if background:
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(background)
    else:
        shape.fill.background()
    if border_color and border_width > 0:
        shape.line.color.rgb = RGBColor.from_string(border_color)
        shape.line.width = Pt(border_width * 0.75)
    else:
        shape.line.fill.background()
    if shape_type == MSO_SHAPE.ROUNDED_RECTANGLE:
        shortest = max(min(box.width, box.height), 1.0)
        shape.adjustments[0] = min(radius / shortest, 0.5)

    frame = shape.text_frame
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.vertical_anchor = MSO_ANCHOR.TOP
    padding = _box_sides(style, "padding")
    frame.margin_left = Emu(int((padding["left"] + border_width) * EMU_PER_PX))
    frame.margin_top = Emu(int((padding["top"] + border_width) * EMU_PER_PX))
    frame.margin_right = Emu(int((padding["right"] + border_width) * EMU_PER_PX))
    frame.margin_bottom = Emu(int((padding["bottom"] + border_width) * EMU_PER_PX))
    if box.runs:
        paragraph = frame.paragraphs[0]
        if box.line_spacing:
            paragraph.line_spacing = box.line_spacing
        default_size = _px(style.get("font-size"), 24) or 24
        _apply_runs(paragraph, box.runs, style, default_size)


def _add_text(slide, box: Box) -> None:
    shape = slide.shapes.add_textbox(
        Emu(int(box.left * EMU_PER_PX)),
        Emu(int(box.top * EMU_PER_PX)),
        Emu(int(box.width * EMU_PER_PX)),
        Emu(int(box.height * EMU_PER_PX)),
    )
    frame = shape.text_frame
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.vertical_anchor = MSO_ANCHOR.TOP
    padding = _box_sides(box.style, "padding")
    border_width, _ = _split_border(box.style.get("border", "") or "")
    frame.margin_left = Emu(int((padding["left"] + border_width) * EMU_PER_PX))
    frame.margin_top = Emu(int((padding["top"] + border_width) * EMU_PER_PX))
    frame.margin_right = Emu(int((padding["right"] + border_width) * EMU_PER_PX))
    frame.margin_bottom = Emu(int((padding["bottom"] + border_width) * EMU_PER_PX))
    paragraph = frame.paragraphs[0]
    if box.line_spacing:
        paragraph.line_spacing = box.line_spacing
    default_size = _px(box.style.get("font-size"), 24) or 24
    _apply_runs(paragraph, box.runs, box.style, default_size)


def _add_image(slide, box: Box) -> None:
    slide.shapes.add_picture(
        box.src,
        Emu(int(box.left * EMU_PER_PX)),
        Emu(int(box.top * EMU_PER_PX)),
        Emu(int(box.width * EMU_PER_PX)),
        Emu(int(box.height * EMU_PER_PX)),
    )


def _add_notes(slide, notes: str) -> None:
    if notes.strip():
        slide.notes_slide.notes_text_frame.text = notes.strip()


def build_deck(drafts: list[Path], fallbacks: dict[int, Path], out: Path) -> None:
    """把草稿页拼成一份 pptx。"""
    presentation = Presentation()
    presentation.slide_width = Emu(CANVAS_W * EMU_PER_PX)
    presentation.slide_height = Emu(CANVAS_H * EMU_PER_PX)
    blank = presentation.slide_layouts[6]

    for index, draft in enumerate(drafts, start=1):
        slide = presentation.slides.add_slide(blank)
        notes = ""
        if index in fallbacks:
            picture = fallbacks[index]
            slide.shapes.add_picture(
                str(picture),
                0,
                0,
                width=presentation.slide_width,
                height=presentation.slide_height,
            )
        else:
            boxes, notes = parse_draft(draft)
            for box in boxes:
                if box.kind == "shape":
                    _add_shape(slide, box)
                elif box.kind == "text":
                    _add_text(slide, box)
                else:
                    _add_image(slide, box)
        _add_notes(slide, notes)

    out.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(str(out))


def parse_fallbacks(values: list[str]) -> dict[int, Path]:
    """解析 --fallback 03=page-03.png 这样的页号-图片对应。"""
    mapping: dict[int, Path] = {}
    for item in values:
        number, _, image = item.partition("=")
        if not image:
            raise DraftError(f"--fallback 写法应为 页号=图片路径，收到 {item}")
        mapping[int(number)] = Path(image)
    return mapping


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把 HTML 草稿页转成原生 pptx")
    parser.add_argument("drafts", nargs="+", help="HTML 草稿文件，按页序")
    parser.add_argument("--out", default="deck.pptx", help="输出 pptx 路径")
    parser.add_argument(
        "--fallback",
        action="append",
        default=[],
        metavar="页号=图片",
        help="该页改用整页图，格式如 03=preview/page-03.png，可重复",
    )
    args = parser.parse_args(argv)

    try:
        fallbacks = parse_fallbacks(args.fallback)
        build_deck([Path(d) for d in args.drafts], fallbacks, Path(args.out))
    except DraftError as exc:
        print(f"转换失败：{exc}", file=sys.stderr)
        return EXIT_ERROR
    except OSError as exc:
        print(f"转换失败：{exc}", file=sys.stderr)
        return EXIT_ERROR

    print(Path(args.out).resolve())
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
