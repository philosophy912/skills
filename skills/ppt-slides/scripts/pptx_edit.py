#!/usr/bin/env python3
"""直接改现有 .pptx：看结构、换文字、换图、删页、换序、插页，以及改几何与样式。

改动一律写到 --out 指定的新文件，不改输入文件。

这个文件分两层：

- **库层**：`Deck` 一次开包、一次写回，上面挂一组纯函数（`set_geom` / `set_style` /
  `split_run` / `add_text` / …）。要改多处时 import 它，写十行调用做完，别每次重写
  「import + EMU 换算 + 遍历 shapes + save」那四行样板。
- **CLI 层**：`main()` 里每个子命令薄薄地包一层库函数，覆盖单点改动。

直改的职责边界是**呈现层微调**：改既有元素的内容与呈现属性，外加新增原生形状、文本框、
线条和表格；不做图表（图表与整页重做走页面代码）。见 docs/adr/0007。
"""

from __future__ import annotations

import argparse
import io
import sys
import zipfile
from copy import deepcopy
from pathlib import Path
from typing import NamedTuple

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_COLOR_TYPE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.exc import PackageNotFoundError
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Pt

EMU_PER_PX = 9525
PX_PER_PT = 4 / 3  # 1pt = 1.333px，dump 里的字号就是 px
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
DRAWING_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"

EXIT_OK = 0
EXIT_ERROR = 1

_KINDS = {
    MSO_SHAPE_TYPE.TEXT_BOX: "文本框",
    MSO_SHAPE_TYPE.AUTO_SHAPE: "形状",
    MSO_SHAPE_TYPE.PICTURE: "图片",
    MSO_SHAPE_TYPE.GROUP: "组合",
    MSO_SHAPE_TYPE.TABLE: "表格",
    MSO_SHAPE_TYPE.CHART: "图表",
    MSO_SHAPE_TYPE.PLACEHOLDER: "占位符",
}

_SHAPE_KINDS = {
    "rect": MSO_SHAPE.RECTANGLE,
    "roundrect": MSO_SHAPE.ROUNDED_RECTANGLE,
    "oval": MSO_SHAPE.OVAL,
}


_UNSUPPORTED_RELS = {
    RT.CHART: "图表",
    RT.DIAGRAM_DATA: "SmartArt",
    RT.DIAGRAM_LAYOUT: "SmartArt",
    RT.DIAGRAM_COLORS: "SmartArt",
    RT.DIAGRAM_QUICK_STYLE: "SmartArt",
    RT.MEDIA: "音视频",
    RT.VIDEO: "音视频",
    RT.AUDIO: "音视频",
    RT.OLE_OBJECT: "嵌入对象",
    RT.PACKAGE: "嵌入对象",
}


class EditError(RuntimeError):
    """无法继续的错误。"""


class ShapeRef(NamedTuple):
    """一个形状引用：dump 里的编号、形状本身、所在组合与组合的页面框。"""

    label: str
    shape: object
    group: object | None
    group_box: tuple | None


# --------------------------------------------------------------------------
# 单位与颜色
# --------------------------------------------------------------------------


def _emu_to_px(emu: int) -> str:
    return f"{emu / EMU_PER_PX:.1f}".rstrip("0").rstrip(".")


def px_to_emu(value: float) -> int:
    """1280×720 画布上的 px 换成 EMU。"""
    return round(value * EMU_PER_PX)


def px_to_pt(value: float) -> Pt:
    """字号：dump 里写 px，pptx 里存 pt。"""
    return Pt(value / PX_PER_PT)


def _rgb(color: str) -> RGBColor:
    value = color.strip().lstrip("#").upper()
    if len(value) != 6 or any(char not in "0123456789ABCDEF" for char in value):
        raise EditError(f"颜色要 6 位十六进制，收到 {color}")
    return RGBColor.from_string(value)


# --------------------------------------------------------------------------
# Deck：一次开包、一次写回
# --------------------------------------------------------------------------


class Deck:
    """一份打开的 pptx。改多处时用它，最后 save 一次。路径收 str 也收 Path。"""

    def __init__(self, presentation: Presentation, src: Path | None = None) -> None:
        self.prs = presentation
        self.src = src

    @classmethod
    def open(cls, src: str | Path) -> Deck:
        path = Path(src)
        return cls(_load(path), path)

    @classmethod
    def open_for_edit(cls, src: str | Path, out: str | Path) -> Deck:
        source, target = Path(src), Path(out)
        if target.resolve() == source.resolve():
            raise EditError("不改原文件：--out 要指向另一个文件")
        return cls.open(source)

    @property
    def slides(self):
        return self.prs.slides

    def indices(self, pages: list[int]) -> list[int]:
        """把用户给的页号（从 1 起）校验成从 0 起的下标，按页序。"""
        return _page_numbers(self.prs, pages)

    def slide(self, page: int):
        return self.prs.slides[self.indices([page])[0]]

    def shape(self, page: int, label: str | None = None, shape_id: int | None = None) -> ShapeRef:
        return resolve_shape(self.slide(page), page, label, shape_id)

    def find(self, text: str, pages: list[int] | None = None) -> list[dict]:
        return find_text(self.prs, text, pages)

    def save(self, out: str | Path) -> None:
        _save(self.prs, Path(out))


def _load(path: Path) -> Presentation:
    if not path.is_file():
        raise EditError(f"找不到文件：{path}")
    try:
        return Presentation(str(path))
    except (OSError, ValueError, KeyError, PackageNotFoundError, zipfile.BadZipFile) as exc:
        raise EditError(f"打不开 {path}：{exc}") from exc


def _open_for_edit(src: Path, out: Path) -> Presentation:
    return Deck.open_for_edit(src, out).prs


def _save(presentation: Presentation, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(str(out))


# --------------------------------------------------------------------------
# 形状遍历与形状引用
# --------------------------------------------------------------------------


def _shape_type(shape):
    """形状类型；python-pptx 认不出的形状返回 None。"""
    try:
        return shape.shape_type
    except (AttributeError, NotImplementedError, ValueError):
        return None


def _kind(shape) -> str:
    kind = _shape_type(shape)
    return "未知形状" if kind is None else _KINDS.get(kind, str(kind))


def _shape_id(shape) -> str:
    try:
        return str(shape.shape_id)
    except (AttributeError, NotImplementedError, ValueError):
        return "?"


def _page_box(shape, group=None, group_box=None):
    """形状在页面上的位置和尺寸（EMU）。group_box 是所在组合自己的页面框。"""
    left, top, width, height = shape.left, shape.top, shape.width, shape.height
    if None in (left, top, width, height):
        return None
    if group is not None and group_box is not None:
        xfrm = group._element.grpSpPr.xfrm
        page_left, page_top, page_width, page_height = group_box
        scale_x = page_width / xfrm.chExt.cx if xfrm.chExt.cx else 1
        scale_y = page_height / xfrm.chExt.cy if xfrm.chExt.cy else 1
        left = page_left + (left - xfrm.chOff.x) * scale_x
        top = page_top + (top - xfrm.chOff.y) * scale_y
        width, height = width * scale_x, height * scale_y
    return left, top, width, height


def _box(box) -> str:
    if box is None:
        return ""
    left, top, width, height = box
    return f" @{_emu_to_px(left)},{_emu_to_px(top)} {_emu_to_px(width)}×{_emu_to_px(height)}"


def _iter_refs(shape, label: str, group=None, group_box=None):
    """产出形状和它的编号，组合里的子形状带 0.1 这样的编号。"""
    yield ShapeRef(label, shape, group, group_box)
    if _shape_type(shape) == MSO_SHAPE_TYPE.GROUP:
        box = _page_box(shape, group, group_box)
        for child_index, child in enumerate(shape.shapes):
            yield from _iter_refs(child, f"{label}.{child_index}", shape, box)


def _walk(slide, page: int, label: str) -> ShapeRef:
    """按 dump 里的位置下标取形状；0.1 这种写法是组合里的子形状。"""
    shape = None
    group = None
    group_box = None
    shapes = slide.shapes
    for depth, part in enumerate(label.split(".")):
        if not part.isdigit():
            raise EditError(f"形状编号应是数字或用 . 连接，收到 [{label}]")
        if depth:
            if _shape_type(shape) != MSO_SHAPE_TYPE.GROUP:
                raise EditError(f"第 {page} 页的 [{label}]：前一级不是组合")
            group, group_box = shape, _page_box(shape, group, group_box)
            shapes = shape.shapes
        index = int(part)
        if not 0 <= index < len(shapes):
            raise EditError(f"第 {page} 页没有形状 [{label}]")
        shape = shapes[index]
    return ShapeRef(label, shape, group, group_box)


def _shape_at(slide, label: str, page: int):
    return _walk(slide, page, label).shape


def resolve_shape(
    slide, page: int, label: str | None = None, shape_id: int | None = None
) -> ShapeRef:
    """形状引用：位置下标（--shape）或 shape_id（--shape-id），二选一。"""
    if (label is None) == (shape_id is None):
        raise EditError("--shape 与 --shape-id 二选一")
    if shape_id is None:
        return _walk(slide, page, label)
    for shape_index, shape in enumerate(slide.shapes):
        for ref in _iter_refs(shape, str(shape_index)):
            if ref.shape.shape_id == shape_id:
                return ref
    raise EditError(f"第 {page} 页没有 shape_id={shape_id} 的形状")


def _text_frames(shape, label: str):
    """形状里所有能改文字的 text_frame，连同形状编号。"""
    if shape.has_text_frame:
        yield label, shape.text_frame
    if _shape_type(shape) == MSO_SHAPE_TYPE.GROUP:
        for child_index, child in enumerate(shape.shapes):
            yield from _text_frames(child, f"{label}.{child_index}")
    elif getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                yield label, cell.text_frame


def find_text(presentation: Presentation, text: str, pages: list[int] | None = None) -> list[dict]:
    """按文本定位形状，返回**全部**候选（含位置下标与 shape_id）。

    不区分大小写；表格单元格也算命中，编号记在表格自己身上。
    """
    if not text:
        raise EditError("--text 不能为空")
    needle = text.lower()
    hits = []
    for index in _page_numbers(presentation, pages or []):
        slide = presentation.slides[index]
        for shape_index, shape in enumerate(slide.shapes):
            for label, frame in _text_frames(shape, str(shape_index)):
                if needle in frame.text.lower():
                    hits.append(
                        {
                            "page": index + 1,
                            "label": label,
                            "shape_id": _shape_id(shape),
                            "kind": _kind(shape),
                            "text": frame.text,
                        }
                    )
    return hits


# --------------------------------------------------------------------------
# 改几何与样式
# --------------------------------------------------------------------------


def set_geom(
    ref: ShapeRef,
    left: float | None = None,
    top: float | None = None,
    width: float | None = None,
    height: float | None = None,
) -> None:
    """改位置和尺寸，单位是 1280×720 画布上的 px（与 dump 一致）。

    组合里的子形状按页面坐标换算回组合内部坐标——照 dump 里看到的值写就行。
    """
    given = {"left": left, "top": top, "width": width, "height": height}
    targets = {key: px_to_emu(value) for key, value in given.items() if value is not None}
    if not targets:
        raise EditError("set-geom 至少给一个 --left / --top / --width / --height")
    group, group_box = ref.group, ref.group_box
    if group is not None and group_box is not None:
        xfrm = group._element.grpSpPr.xfrm
        page_left, page_top, page_width, page_height = group_box
        scale_x = page_width / xfrm.chExt.cx if xfrm.chExt.cx else 1
        scale_y = page_height / xfrm.chExt.cy if xfrm.chExt.cy else 1
        if "left" in targets:
            targets["left"] = round((targets["left"] - page_left) / scale_x + xfrm.chOff.x)
        if "top" in targets:
            targets["top"] = round((targets["top"] - page_top) / scale_y + xfrm.chOff.y)
        if "width" in targets:
            targets["width"] = round(targets["width"] / scale_x)
        if "height" in targets:
            targets["height"] = round(targets["height"] / scale_y)
    for key, value in targets.items():
        setattr(ref.shape, key, Emu(value))


def _runs(shape) -> list:
    if not shape.has_text_frame:
        raise EditError(f"这个形状是{_kind(shape)}，没有文字可改样式")
    return [run for paragraph in shape.text_frame.paragraphs for run in paragraph.runs]


def _set_ea_font(run, typeface: str) -> None:
    """把字体名同时写进 <a:ea>：只写 latin 的话中文会落到回退字体上。"""
    rpr = run.font._rPr
    if rpr is None:
        return
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        ea = OxmlElement("a:ea")
        rpr.insert_element_before(ea, "a:cs", "a:sym", "a:hlinkClick", "a:hlinkMouseOver")
    ea.set("typeface", typeface)


def set_style(
    shape,
    color: str | None = None,
    size: float | None = None,
    font: str | None = None,
    bold: int | None = None,
    run: int | None = None,
) -> int:
    """改 run 的颜色、字号（px）、字体、粗细；run 省略则改形状里全部 run。返回改动的 run 数。"""
    runs = _runs(shape)
    if not runs:
        raise EditError("这个形状里没有 run")
    if run is None:
        targets = runs
    else:
        if not 0 <= run < len(runs):
            raise EditError(f"第 {run} 个 run 不存在：这个形状有 {len(runs)} 个 run")
        targets = [runs[run]]
    for item in targets:
        if color is not None:
            item.font.color.rgb = _rgb(color)
        if size is not None:
            item.font.size = px_to_pt(size)
        if bold is not None:
            item.font.bold = bool(bold)
        if font is not None:
            item.font.name = font
            _set_ea_font(item, font)
    return len(targets)


def split_run(shape, run: int, at: int, color: str | None = None):
    """把第 run 个 run 从第 at 个字符后拆成两段，后半段可单独上色。

    后半段深拷贝原 run 的 <a:rPr>，字体名、字号、粗细都继承，只有颜色不同。
    run 的序号跨段落连续数，从 0 起。
    """
    runs = _runs(shape)
    if not 0 <= run < len(runs):
        raise EditError(f"第 {run} 个 run 不存在：这个形状有 {len(runs)} 个 run")
    paragraph, position, target = [
        (paragraph, position, item)
        for paragraph in shape.text_frame.paragraphs
        for position, item in enumerate(paragraph.runs)
    ][run]
    text = target.text
    if not 0 < at < len(text):
        raise EditError(f"--at 要在 1 到 {len(text) - 1} 之间，收到 {at}")
    target._r.addnext(deepcopy(target._r))
    target.text = text[:at]
    second = paragraph.runs[position + 1]
    second.text = text[at:]
    if color is not None:
        second.font.color.rgb = _rgb(color)
    return target, second


# --------------------------------------------------------------------------
# 新增形状（原生，零新增 package 部件）
# --------------------------------------------------------------------------


def add_text(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    size: float | None = None,
    color: str | None = None,
    font: str | None = None,
    bold: int | None = None,
):
    """加一个文本框。text 里的换行落成新段落。

    新加的形状不继承母版与主题的默认格式，样式不显式给就会和原页对不上。
    """
    box = slide.shapes.add_textbox(
        Emu(px_to_emu(left)), Emu(px_to_emu(top)), Emu(px_to_emu(width)), Emu(px_to_emu(height))
    )
    frame = box.text_frame
    frame.word_wrap = True
    for index, line in enumerate(text.split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.add_run().text = line
    if any(value is not None for value in (size, color, font, bold)):
        set_style(box, color=color, size=size, font=font, bold=bold)
    return box


def add_shape(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    kind: str = "rect",
    line: str | None = None,
    fill: str | None = None,
):
    """加一个原生形状。fill 省略则不填色（只有边框），避免落成主题默认色。"""
    if kind not in _SHAPE_KINDS:
        raise EditError(f"--kind 只支持 {' / '.join(_SHAPE_KINDS)}，收到 {kind}")
    shape = slide.shapes.add_shape(
        _SHAPE_KINDS[kind],
        Emu(px_to_emu(left)),
        Emu(px_to_emu(top)),
        Emu(px_to_emu(width)),
        Emu(px_to_emu(height)),
    )
    if fill is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(fill)
    if line is not None:
        shape.line.color.rgb = _rgb(line)
    return shape


def add_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    rows: int,
    cols: int,
    data: str | None = None,
):
    """加一个原生表格。data 用 ; 分行、, 分列，省略则留空。"""
    if rows < 1 or cols < 1:
        raise EditError(f"--rows 与 --cols 至少是 1，收到 {rows}×{cols}")
    graphic_frame = slide.shapes.add_table(
        rows,
        cols,
        Emu(px_to_emu(left)),
        Emu(px_to_emu(top)),
        Emu(px_to_emu(width)),
        Emu(px_to_emu(height)),
    )
    if data:
        cells = [row.split(",") for row in data.split(";")]
        if len(cells) != rows or any(len(row) != cols for row in cells):
            raise EditError(f"--data 应是 {rows} 行 × {cols} 列，用 ; 分行、, 分列")
        for row_index, row in enumerate(cells):
            for col_index, value in enumerate(row):
                graphic_frame.table.cell(row_index, col_index).text = value
    return graphic_frame


def add_connector(slide, x1: float, y1: float, x2: float, y2: float, line: str | None = None):
    """加一条直线连接线。"""
    connector = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        Emu(px_to_emu(x1)),
        Emu(px_to_emu(y1)),
        Emu(px_to_emu(x2)),
        Emu(px_to_emu(y2)),
    )
    if line is not None:
        connector.line.color.rgb = _rgb(line)
    return connector


def _drop_unused_image_rels(part) -> None:
    """页上没人引用的图片关系摘掉，免得删了形状还把图留在包里。"""
    used = {node.get(f"{REL_NS}embed") for node in part._element.iter()}
    for rel_id, rel in list(part.rels.items()):
        if rel.reltype == RT.IMAGE and rel_id not in used:
            part.drop_rel(rel_id)


def delete_shape(ref: ShapeRef) -> str:
    """删掉一个形状，返回它的类型名。"""
    kind = _kind(ref.shape)
    part = ref.shape.part
    ref.shape._element.getparent().remove(ref.shape._element)
    _drop_unused_image_rels(part)
    return kind


# --------------------------------------------------------------------------
# 整份与整页的改动
# --------------------------------------------------------------------------


def _font(shape) -> str:
    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            font = run.font
            parts = []
            if font.size is not None:
                parts.append(
                    f"{_emu_to_px(int(font.size.pt * 12700))}px/{700 if font.bold else 400}"
                )
            color = font.color
            if color.type == MSO_COLOR_TYPE.RGB:
                parts.append(f"#{color.rgb}")
            elif color.type == MSO_COLOR_TYPE.SCHEME:
                parts.append(f"主题色 {color.theme_color.name}")
            if parts:
                return "  " + " ".join(parts)
    return ""


def _shape_lines(shape, index: str, indent: str, group=None, group_box=None) -> list[str]:
    kind = _kind(shape)
    box = _page_box(shape, group, group_box)
    line = f"{indent}- [{index}] (id={_shape_id(shape)}) {kind}{_box(box)}"
    if shape.has_text_frame:
        text = " / ".join(p.text for p in shape.text_frame.paragraphs)
        if text:
            line += f"{_font(shape)}  「{text}」"
    elif _shape_type(shape) == MSO_SHAPE_TYPE.PICTURE:
        image = shape.image
        line += f"  {image.size[0]}×{image.size[1]}px {image.sha1[:8]}"
    lines = [line]
    if _shape_type(shape) == MSO_SHAPE_TYPE.GROUP:
        for child_index, child in enumerate(shape.shapes):
            lines += _shape_lines(child, f"{index}.{child_index}", indent + "  ", shape, box)
    elif getattr(shape, "has_table", False):
        table = shape.table
        lines[0] += f"  {len(table.rows)}×{len(table.columns)}"
        for row in table.rows:
            cells = " | ".join(cell.text.replace("\n", " ") for cell in row.cells)
            lines.append(f"{indent}    | {cells} |")
    return lines


def _page_numbers(presentation: Presentation, pages: list[int]) -> list[int]:
    """把用户给的页号（从 1 起）校验成从 0 起的下标，按页序。"""
    total = len(presentation.slides)
    if not pages:
        return list(range(total))
    for page in pages:
        if not 1 <= page <= total:
            raise EditError(f"没有第 {page} 页：这份 deck 共 {total} 页")
    return sorted({page - 1 for page in pages})


def _replace_in_frame(frame, old: str, new: str) -> tuple[int, list[str]]:
    """返回（替换处数，跨 run 没改的段落原文）。"""
    count = 0
    cross_run = []
    for paragraph in frame.paragraphs:
        original = "".join(run.text for run in paragraph.runs)
        total = original.count(old)
        if not total:
            continue
        hits = 0
        for run in paragraph.runs:
            if old in run.text:
                hits += run.text.count(old)
                run.text = run.text.replace(old, new)
        count += hits
        if total > hits:
            cross_run.append(original)
    return count, cross_run


def replace_text(
    src: Path, out: Path, old: str, new: str, pages: list[int], notes: bool
) -> tuple[int, list[str]]:
    """把 old 换成 new，只动单个 run 内部的匹配，保住原格式。"""
    deck = Deck.open_for_edit(src, out)
    if not old:
        raise EditError("--old 不能为空")
    count = 0
    cross_run = []
    for index in deck.indices(pages):
        slide = deck.slides[index]
        for shape_index, shape in enumerate(slide.shapes):
            for label, frame in _text_frames(shape, str(shape_index)):
                hits, missed = _replace_in_frame(frame, old, new)
                count += hits
                cross_run += [f"第 {index + 1} 页 [{label}]：{text}" for text in missed]
        if notes and slide.has_notes_slide:
            hits, missed = _replace_in_frame(slide.notes_slide.notes_text_frame, old, new)
            count += hits
            cross_run += [f"第 {index + 1} 页讲：{text}" for text in missed]
    if not count:
        detail = (
            f"；有 {len(cross_run)} 处跨 run 的匹配，脚本不处理，用 python-pptx 现场改：{cross_run[0]}"
            if cross_run
            else ""
        )
        raise EditError(f"没有找到「{old}」{detail}")
    deck.save(out)
    return count, cross_run


def replace_image(src: Path, out: Path, page: int, label: str, image: Path) -> None:
    """换掉一页里的某张图，位置、尺寸、裁剪都不动。"""
    deck = Deck.open_for_edit(src, out)
    if not image.is_file():
        raise EditError(f"找不到图片：{image}")
    slide = deck.slide(page)
    shape = _shape_at(slide, label, page)
    if _shape_type(shape) != MSO_SHAPE_TYPE.PICTURE:
        raise EditError(f"第 {page} 页的 [{label}] 不是图片，是{_kind(shape)}")
    try:
        _, rel_id = shape.part.get_or_add_image_part(str(image))
    except OSError as exc:
        raise EditError(f"图片不能用：{image}（{exc}）") from exc
    blip = shape._element.blipFill.blip
    old_rel_id = blip.rEmbed
    blip.rEmbed = rel_id
    if not any(node.get(f"{REL_NS}embed") == old_rel_id for node in slide._element.iter()):
        shape.part.drop_rel(old_rel_id)  # 旧图没人用了才摘掉
    deck.save(out)


def _drop_links_to(presentation: Presentation, removed: list) -> None:
    """别的页有跳转到被删页的超链接时，连链接一起摘掉。"""
    for slide in presentation.slides:
        for rel_id, rel in list(slide.part.rels.items()):
            if rel.reltype != RT.SLIDE or rel.is_external or rel.target_part not in removed:
                continue
            for tag in ("hlinkClick", "hlinkHover"):
                for node in list(slide._element.iter(f"{DRAWING_NS}{tag}")):
                    if node.get(f"{REL_NS}id") == rel_id:
                        node.getparent().remove(node)
            slide.part.drop_rel(rel_id)


def delete_slides(src: Path, out: Path, pages: list[int]) -> int:
    """删掉指定页，返回剩下的页数。"""
    deck = Deck.open_for_edit(src, out)
    presentation = deck.prs
    indices = deck.indices(pages)
    removed = [presentation.slides[index].part for index in indices]
    for index in reversed(indices):
        slide_id = presentation.slides._sldIdLst[index]
        presentation.part.drop_rel(slide_id.rId)
        presentation.slides._sldIdLst.remove(slide_id)
    _drop_links_to(presentation, removed)
    deck.save(out)
    return len(presentation.slides)


def reorder_slides(src: Path, out: Path, order: str) -> None:
    """按 1 起的页号序列重排；序列要把每一页各写一次。"""
    deck = Deck.open_for_edit(src, out)
    presentation = deck.prs
    total = len(presentation.slides)
    try:
        wanted = [int(item) for item in order.split(",")]
    except ValueError:
        raise EditError(f"--order 应是逗号分隔的页号，收到 {order}") from None
    if sorted(wanted) != list(range(1, total + 1)):
        raise EditError(f"--order 要把 {total} 页各写一次，收到 {order}")
    id_list = presentation.slides._sldIdLst
    slide_ids = list(id_list)
    for slide_id in slide_ids:
        id_list.remove(slide_id)
    for page in wanted:
        id_list.append(slide_ids[page - 1])
    deck.save(out)


def _remap_rel_ids(element, rel_map: dict[str, str]) -> None:
    """把复制过来的形状里指向源页的 r:embed / r:link / r:id 换成目标页的关系号。"""
    for node in element.iter():
        for name, value in list(node.attrib.items()):
            if name.startswith(REL_NS) and value in rel_map:
                node.set(name, rel_map[value])


def insert_slide(src: Path, out: Path, source: Path, at: int | None) -> str | None:
    """把 source 里那唯一的一页插到 at（从 1 起，省略则追加到末尾）。

    只带形状、图片、超链接和讲；源页的背景、母版、切换效果不带过来。
    返回画布不一致时的警告文字，一致则返回 None。
    """
    deck = Deck.open_for_edit(src, out)
    presentation = deck.prs
    if out.resolve() == source.resolve():
        raise EditError("不改源文件：--out 要指向另一个文件")
    source_presentation = _load(source)
    if len(source_presentation.slides) != 1:
        raise EditError(f"源文件应只有一页，{source.name} 有 {len(source_presentation.slides)} 页")
    total = len(presentation.slides)
    position = total + 1 if at is None else at
    if not 1 <= position <= total + 1:
        raise EditError(
            f"插到第 {position} 页不对：这份 deck 共 {total} 页，只能插在 1 到 {total + 1}"
        )

    source_slide = source_presentation.slides[0]
    blank = min(presentation.slide_layouts, key=lambda layout: len(layout.placeholders))
    slide = presentation.slides.add_slide(blank)
    for shape in list(slide.shapes):
        shape._element.getparent().remove(shape._element)

    rel_map = {}
    for rel_id, rel in source_slide.part.rels.items():
        if rel.reltype == RT.SLIDE_LAYOUT:
            continue
        if rel.reltype == RT.NOTES_SLIDE:
            continue
        if rel.is_external:
            rel_map[rel_id] = slide.part.rels.get_or_add_ext_rel(rel.reltype, rel.target_ref)
        elif rel.reltype == RT.IMAGE:
            _, rel_map[rel_id] = slide.part.get_or_add_image_part(io.BytesIO(rel.target_part.blob))
        else:
            kind = _UNSUPPORTED_RELS.get(rel.reltype, rel.reltype.rsplit("/", 1)[-1])
            raise EditError(f"源页带不走它身上的{kind}，这页插不了")

    for shape in source_slide.shapes:
        element = deepcopy(shape._element)
        _remap_rel_ids(element, rel_map)
        slide.shapes._spTree.append(element)
    if source_slide.has_notes_slide:
        slide.notes_slide.notes_text_frame.text = source_slide.notes_slide.notes_text_frame.text

    id_list = presentation.slides._sldIdLst
    new_id = list(id_list)[-1]
    id_list.remove(new_id)
    id_list.insert(position - 1, new_id)
    deck.save(out)

    if (source_presentation.slide_width, source_presentation.slide_height) != (
        presentation.slide_width,
        presentation.slide_height,
    ):
        return (
            f"源页画布 {_emu_to_px(source_presentation.slide_width)}×{_emu_to_px(source_presentation.slide_height)}"
            f" 与目标 {_emu_to_px(presentation.slide_width)}×{_emu_to_px(presentation.slide_height)} 不同，"
            "形状按原坐标保留，没有缩放"
        )
    return None


def dump(path: Path, pages: list[int]) -> str:
    """列出每页的形状、文字、字号、位置和讲。

    每行同时给两种形状引用：方括号是位置下标（删改后会变），(id=…) 是 shape_id。
    """
    deck = Deck.open(path)
    presentation = deck.prs
    total = len(presentation.slides)
    lines = [
        f"{path.name}  {total} 页  画布 {_emu_to_px(presentation.slide_width)}×{_emu_to_px(presentation.slide_height)}"
    ]
    for index in deck.indices(pages):
        slide = presentation.slides[index]
        lines.append(f"## 第 {index + 1} 页  版式 {slide.slide_layout.name}")
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append(f"讲：{notes}")
        for shape_index, shape in enumerate(slide.shapes):
            lines += _shape_lines(shape, str(shape_index), "")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="直接改现有 .pptx；改动写到 --out，不改输入文件")
    sub = parser.add_subparsers(dest="command", required=True)
    out_arg = argparse.ArgumentParser(add_help=False)
    out_arg.add_argument("--out", required=True, help="输出文件，不能是输入文件")
    page_arg = argparse.ArgumentParser(add_help=False)
    page_arg.add_argument("--page", type=int, required=True, help="第几页，从 1 起")
    # 形状引用：位置下标或 shape_id，二选一
    ref_arg = argparse.ArgumentParser(add_help=False)
    ref_group = ref_arg.add_mutually_exclusive_group(required=True)
    ref_group.add_argument("--shape", help="dump 方括号里的位置下标，如 1 或 0.1；删改后会变")
    ref_group.add_argument("--shape-id", type=int, help="dump 里的 (id=…)，页内唯一、跨页重复")

    p = sub.add_parser("dump", help="列出每页形状、文字、字号、位置、讲")
    p.add_argument("pptx")
    p.add_argument("--page", type=int, action="append", default=[], help="只看这一页，可重复")

    p = sub.add_parser("find", help="按文本定位形状，输出全部候选")
    p.add_argument("pptx")
    p.add_argument("--text", required=True, help="要找的文字，不区分大小写")
    p.add_argument("--page", type=int, action="append", default=[], help="只找这一页，可重复")

    p = sub.add_parser(
        "replace-text",
        parents=[out_arg],
        help="把 old 换成 new，保住原格式；跨 run 的匹配只报告不改",
    )
    p.add_argument("pptx")
    p.add_argument("--old", required=True)
    p.add_argument("--new", required=True)
    p.add_argument("--page", type=int, action="append", default=[], help="只改这一页，可重复")
    p.add_argument("--notes", action="store_true", help="连「讲」一起改")

    p = sub.add_parser("replace-image", parents=[out_arg], help="换掉一页里的某张图，位置尺寸不变")
    p.add_argument("pptx")
    p.add_argument("--page", type=int, required=True, help="第几页，从 1 起")
    p.add_argument("--shape", required=True, help="dump 里的形状编号，如 1 或 0.1")
    p.add_argument("--image", required=True, help="新图片路径")

    p = sub.add_parser("delete", parents=[out_arg], help="删掉指定页")
    p.add_argument("pptx")
    p.add_argument("--page", type=int, action="append", required=True, help="删这一页，可重复")

    p = sub.add_parser("reorder", parents=[out_arg], help="重排页序")
    p.add_argument("pptx")
    p.add_argument("--order", required=True, help="新的页序，如 3,1,2")

    p = sub.add_parser("insert", parents=[out_arg], help="把另一份 pptx 里那唯一的一页插进来")
    p.add_argument("pptx")
    p.add_argument("--source", required=True, help="只有一页的 pptx")
    p.add_argument("--at", type=int, help="插到第几页，从 1 起；省略则追加到末尾")

    p = sub.add_parser(
        "set-geom", parents=[out_arg, page_arg, ref_arg], help="改形状的位置和尺寸（px）"
    )
    p.add_argument("pptx")
    p.add_argument("--left", type=float, help="左边距 px")
    p.add_argument("--top", type=float, help="上边距 px")
    p.add_argument("--width", type=float, help="宽 px")
    p.add_argument("--height", type=float, help="高 px")

    p = sub.add_parser(
        "set-style", parents=[out_arg, page_arg, ref_arg], help="改 run 的颜色、字号、字体、粗细"
    )
    p.add_argument("pptx")
    p.add_argument("--run", type=int, help="只改第几个 run（从 0 起，跨段落连续数）；省略则改全部")
    p.add_argument("--color", help="6 位十六进制")
    p.add_argument("--size", type=float, help="字号 px（39pt 就是 52px）")
    p.add_argument("--font", help="字体名，同时写进 latin 和 ea")
    p.add_argument("--bold", type=int, choices=[0, 1], help="1 粗体，0 常规")

    p = sub.add_parser(
        "split-run", parents=[out_arg, page_arg, ref_arg], help="把一个 run 按字符位置拆成两段"
    )
    p.add_argument("pptx")
    p.add_argument("--run", type=int, required=True, help="第几个 run（从 0 起，跨段落连续数）")
    p.add_argument("--at", type=int, required=True, help="从第几个字符后拆开（从 1 起）")
    p.add_argument("--color", help="给后半段单独上色，6 位十六进制")

    p = sub.add_parser(
        "add-text", parents=[out_arg, page_arg], help="加一个文本框；样式必须显式给全"
    )
    p.add_argument("pptx")
    p.add_argument("--left", type=float, required=True)
    p.add_argument("--top", type=float, required=True)
    p.add_argument("--width", type=float, required=True)
    p.add_argument("--height", type=float, required=True)
    p.add_argument("--text", required=True, help="换行落成新段落")
    p.add_argument("--size", type=float, required=True, help="字号 px")
    p.add_argument("--color", required=True, help="6 位十六进制")
    p.add_argument("--font", help="字体名，同时写进 latin 和 ea")
    p.add_argument("--bold", type=int, choices=[0, 1], help="1 粗体，0 常规")

    p = sub.add_parser("add-shape", parents=[out_arg, page_arg], help="加一个原生形状")
    p.add_argument("pptx")
    p.add_argument("--left", type=float, required=True)
    p.add_argument("--top", type=float, required=True)
    p.add_argument("--width", type=float, required=True)
    p.add_argument("--height", type=float, required=True)
    p.add_argument("--kind", default="rect", choices=sorted(_SHAPE_KINDS), help="形状种类")
    p.add_argument("--line", required=True, help="边框颜色，6 位十六进制")
    p.add_argument("--fill", help="填充颜色，6 位十六进制；省略则不填色")

    p = sub.add_parser("add-table", parents=[out_arg, page_arg], help="加一个原生表格")
    p.add_argument("pptx")
    p.add_argument("--left", type=float, required=True)
    p.add_argument("--top", type=float, required=True)
    p.add_argument("--width", type=float, required=True)
    p.add_argument("--height", type=float, required=True)
    p.add_argument("--rows", type=int, required=True)
    p.add_argument("--cols", type=int, required=True)
    p.add_argument("--data", help="单元格内容，用 ; 分行、, 分列")

    p = sub.add_parser("add-connector", parents=[out_arg, page_arg], help="加一条直线连接线")
    p.add_argument("pptx")
    p.add_argument("--x1", type=float, required=True)
    p.add_argument("--y1", type=float, required=True)
    p.add_argument("--x2", type=float, required=True)
    p.add_argument("--y2", type=float, required=True)
    p.add_argument("--line", help="线条颜色，6 位十六进制")

    p = sub.add_parser("delete-shape", parents=[out_arg, page_arg, ref_arg], help="删掉一个形状")
    p.add_argument("pptx")

    args = parser.parse_args(argv)
    src = Path(args.pptx)
    try:
        if args.command == "dump":
            print(dump(src, args.page))
        elif args.command == "find":
            hits = find_text(Deck.open(src).prs, args.text, args.page)
            if not hits:
                raise EditError(f"没有形状含「{args.text}」")
            for hit in hits:
                print(
                    f"第 {hit['page']} 页 [{hit['label']}] (id={hit['shape_id']}) "
                    f"{hit['kind']}  「{hit['text']}」"
                )
            print(f"共 {len(hits)} 处候选；--shape 填方括号编号，--shape-id 填 (id=…)")
        elif args.command == "replace-text":
            count, cross_run = replace_text(
                src, Path(args.out), args.old, args.new, args.page, args.notes
            )
            print(f"替换 {count} 处 → {args.out}")
            for item in cross_run:
                print(f"警告：跨 run 的匹配没改，{item}")
        elif args.command == "replace-image":
            replace_image(src, Path(args.out), args.page, args.shape, Path(args.image))
            print(f"已换图 → {args.out}")
        elif args.command == "delete":
            left = delete_slides(src, Path(args.out), args.page)
            print(f"删掉 {len(set(args.page))} 页，剩 {left} 页 → {args.out}")
        elif args.command == "reorder":
            reorder_slides(src, Path(args.out), args.order)
            print(f"已按 {args.order} 重排 → {args.out}")
        elif args.command == "insert":
            warning = insert_slide(src, Path(args.out), Path(args.source), args.at)
            print(f"已插页 → {args.out}")
            if warning:
                print(f"警告：{warning}")
        elif args.command == "set-geom":
            deck = Deck.open_for_edit(src, Path(args.out))
            ref = deck.shape(args.page, args.shape, args.shape_id)
            set_geom(ref, args.left, args.top, args.width, args.height)
            deck.save(Path(args.out))
            print(f"已改第 {args.page} 页 [{ref.label}] 的位置尺寸 → {args.out}")
        elif args.command == "set-style":
            deck = Deck.open_for_edit(src, Path(args.out))
            ref = deck.shape(args.page, args.shape, args.shape_id)
            count = set_style(ref.shape, args.color, args.size, args.font, args.bold, args.run)
            deck.save(Path(args.out))
            print(f"已改第 {args.page} 页 [{ref.label}] 的 {count} 个 run → {args.out}")
        elif args.command == "split-run":
            deck = Deck.open_for_edit(src, Path(args.out))
            ref = deck.shape(args.page, args.shape, args.shape_id)
            split_run(ref.shape, args.run, args.at, args.color)
            deck.save(Path(args.out))
            print(f"已拆第 {args.page} 页 [{ref.label}] 的第 {args.run} 个 run → {args.out}")
        elif args.command == "add-text":
            deck = Deck.open_for_edit(src, Path(args.out))
            add_text(
                deck.slide(args.page),
                args.left,
                args.top,
                args.width,
                args.height,
                args.text,
                args.size,
                args.color,
                args.font,
                args.bold,
            )
            deck.save(Path(args.out))
            print(f"已加文本框 → {args.out}")
        elif args.command == "add-shape":
            deck = Deck.open_for_edit(src, Path(args.out))
            add_shape(
                deck.slide(args.page),
                args.left,
                args.top,
                args.width,
                args.height,
                args.kind,
                args.line,
                args.fill,
            )
            deck.save(Path(args.out))
            print(f"已加形状 → {args.out}")
        elif args.command == "add-table":
            deck = Deck.open_for_edit(src, Path(args.out))
            add_table(
                deck.slide(args.page),
                args.left,
                args.top,
                args.width,
                args.height,
                args.rows,
                args.cols,
                args.data,
            )
            deck.save(Path(args.out))
            print(f"已加表格 → {args.out}")
        elif args.command == "add-connector":
            deck = Deck.open_for_edit(src, Path(args.out))
            add_connector(deck.slide(args.page), args.x1, args.y1, args.x2, args.y2, args.line)
            deck.save(Path(args.out))
            print(f"已加连接线 → {args.out}")
        elif args.command == "delete-shape":
            deck = Deck.open_for_edit(src, Path(args.out))
            ref = deck.shape(args.page, args.shape, args.shape_id)
            kind = delete_shape(ref)
            deck.save(Path(args.out))
            print(f"已删第 {args.page} 页 [{ref.label}] 的{kind} → {args.out}")
    except EditError as exc:
        print(f"编辑失败：{exc}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
