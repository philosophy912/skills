#!/usr/bin/env python3
"""直接改现有 .pptx：看结构、换文字、换图、删页、换序、插页。

改动一律写到 --out 指定的新文件，不改输入文件。
"""

from __future__ import annotations

import argparse
import io
import sys
import zipfile
from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.exc import PackageNotFoundError
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

EMU_PER_PX = 9525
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


def _emu_to_px(emu: int) -> str:
    return f"{emu / EMU_PER_PX:.1f}".rstrip("0").rstrip(".")


def _load(path: Path) -> Presentation:
    if not path.is_file():
        raise EditError(f"找不到文件：{path}")
    try:
        return Presentation(str(path))
    except (OSError, ValueError, KeyError, PackageNotFoundError, zipfile.BadZipFile) as exc:
        raise EditError(f"打不开 {path}：{exc}") from exc


def _open_for_edit(src: Path, out: Path) -> Presentation:
    if out.resolve() == src.resolve():
        raise EditError("不改原文件：--out 要指向另一个文件")
    return _load(src)


def _shape_type(shape):
    """形状类型；python-pptx 认不出的形状返回 None。"""
    try:
        return shape.shape_type
    except (AttributeError, NotImplementedError, ValueError):
        return None


def _kind(shape) -> str:
    kind = _shape_type(shape)
    return "未知形状" if kind is None else _KINDS.get(kind, str(kind))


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
    line = f"{indent}- [{index}] {kind}{_box(box)}"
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
    presentation = _open_for_edit(src, out)
    if not old:
        raise EditError("--old 不能为空")
    count = 0
    cross_run = []
    for index in _page_numbers(presentation, pages):
        slide = presentation.slides[index]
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
    _save(presentation, out)
    return count, cross_run


def _shape_at(slide, label: str, page: int):
    """按 dump 里的编号取形状；0.1 这种写法是组合里的子形状。"""
    shape = None
    shapes = slide.shapes
    for depth, part in enumerate(label.split(".")):
        if not part.isdigit():
            raise EditError(f"形状编号应是数字或用 . 连接，收到 [{label}]")
        if depth:
            if _shape_type(shape) != MSO_SHAPE_TYPE.GROUP:
                raise EditError(f"第 {page} 页的 [{label}]：前一级不是组合")
            shapes = shape.shapes
        index = int(part)
        if not 0 <= index < len(shapes):
            raise EditError(f"第 {page} 页没有形状 [{label}]")
        shape = shapes[index]
    return shape


def replace_image(src: Path, out: Path, page: int, label: str, image: Path) -> None:
    """换掉一页里的某张图，位置、尺寸、裁剪都不动。"""
    presentation = _open_for_edit(src, out)
    if not image.is_file():
        raise EditError(f"找不到图片：{image}")
    slide = presentation.slides[_page_numbers(presentation, [page])[0]]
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
    _save(presentation, out)


def _save(presentation: Presentation, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(str(out))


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
    presentation = _open_for_edit(src, out)
    indices = _page_numbers(presentation, pages)
    removed = [presentation.slides[index].part for index in indices]
    for index in reversed(indices):
        slide_id = presentation.slides._sldIdLst[index]
        presentation.part.drop_rel(slide_id.rId)
        presentation.slides._sldIdLst.remove(slide_id)
    _drop_links_to(presentation, removed)
    _save(presentation, out)
    return len(presentation.slides)


def reorder_slides(src: Path, out: Path, order: str) -> None:
    """按 1 起的页号序列重排；序列要把每一页各写一次。"""
    presentation = _open_for_edit(src, out)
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
    _save(presentation, out)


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
    presentation = _open_for_edit(src, out)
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
    _save(presentation, out)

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
    """列出每页的形状、文字、字号、位置和讲。"""
    presentation = _load(path)
    total = len(presentation.slides)
    lines = [
        f"{path.name}  {total} 页  画布 {_emu_to_px(presentation.slide_width)}×{_emu_to_px(presentation.slide_height)}"
    ]
    for index in _page_numbers(presentation, pages):
        slide = presentation.slides[index]
        lines.append(f"## 第 {index + 1} 页  版式 {slide.slide_layout.name}")
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append(f"讲：{notes}")
        for shape_index, shape in enumerate(slide.shapes):
            lines += _shape_lines(shape, str(shape_index), "")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="直接改现有 .pptx；改动写到 --out，不改输入文件")
    sub = parser.add_subparsers(dest="command", required=True)
    out_arg = argparse.ArgumentParser(add_help=False)
    out_arg.add_argument("--out", required=True, help="输出文件，不能是输入文件")

    p = sub.add_parser("dump", help="列出每页形状、文字、字号、位置、讲")
    p.add_argument("pptx")
    p.add_argument("--page", type=int, action="append", default=[], help="只看这一页，可重复")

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

    args = parser.parse_args(argv)
    try:
        if args.command == "dump":
            print(dump(Path(args.pptx), args.page))
        elif args.command == "replace-text":
            count, cross_run = replace_text(
                Path(args.pptx), Path(args.out), args.old, args.new, args.page, args.notes
            )
            print(f"替换 {count} 处 → {args.out}")
            for item in cross_run:
                print(f"警告：跨 run 的匹配没改，{item}")
        elif args.command == "replace-image":
            replace_image(Path(args.pptx), Path(args.out), args.page, args.shape, Path(args.image))
            print(f"已换图 → {args.out}")
        elif args.command == "delete":
            left = delete_slides(Path(args.pptx), Path(args.out), args.page)
            print(f"删掉 {len(set(args.page))} 页，剩 {left} 页 → {args.out}")
        elif args.command == "reorder":
            reorder_slides(Path(args.pptx), Path(args.out), args.order)
            print(f"已按 {args.order} 重排 → {args.out}")
        elif args.command == "insert":
            warning = insert_slide(Path(args.pptx), Path(args.out), Path(args.source), args.at)
            print(f"已插页 → {args.out}")
            if warning:
                print(f"警告：{warning}")
    except EditError as exc:
        print(f"编辑失败：{exc}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
