#!/usr/bin/env python3
"""交付前检查：只读 pptx，输出报告，不改文件。

只收**跨机器可复现**的机械项——纯几何与纯算术，不依赖字体度量、不依赖渲染。
判定标准见 docs/adr/0008：掉行（要字体度量）和「相邻形状该不该对齐」（没有客观基准）
都不在这里，交给看图自查。

检查项：

- **越界**：形状出了画布。无填充的文本框框高是名义值，只查水平越界和顶边出界。
- **图片被放大**：显示尺寸大于原始像素（有效 DPI < 96），渲出来会糊。
- **图片宽高比失配**：框在拉伸图，形状比与原始像素比相差超过阈值。
- **连接线端点未对齐**：带箭头的连接线，端点没落在任何形状的边界或中心线上。
- **碎片 run**：同一段落里相邻的两个 run 颜色、字号、字体全一样，多半是上次拆 run 留下的。
- **术语残留**：`--banned-words` 传入的词表，逐页正文加「讲」一起搜。

命中不阻断交付；要硬门禁加 `--fail-on-hit`。
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from pptx import Presentation
from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx_edit import (
    EMU_PER_PX,
    EditError,
    _emu_to_px,
    _iter_refs,
    _kind,
    _page_box,
    _shape_id,
    _shape_type,
    _text_frames,
)

EMU_PER_INCH = 914400

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_HITS = 3

CHECKS = ("越界", "图片被放大", "图片宽高比失配", "连接线端点未对齐", "碎片 run", "术语残留")


@dataclass
class Finding:
    """一条命中。"""

    check: str
    page: int
    label: str
    shape_id: str
    detail: str

    def line(self) -> str:
        where = f"第 {self.page} 页 [{self.label}] (id={self.shape_id})"
        return f"- {where} {self.detail}"


# --------------------------------------------------------------------------
# 单项检查
# --------------------------------------------------------------------------


def _is_nominal_text_box(shape) -> bool:
    """无填充的文本框：框高是名义值，文字只占顶部，不能按框高判越界。"""
    if _shape_type(shape) != MSO_SHAPE_TYPE.TEXT_BOX:
        return False
    try:
        return shape.fill.type in (None, MSO_FILL.BACKGROUND)
    except (AttributeError, TypeError, ValueError):
        return False


def check_bounds(slide, page: int, canvas: tuple[int, int], tolerance: int) -> list[Finding]:
    """形状出了画布。canvas 是 (宽, 高) 的 EMU。"""
    canvas_w, canvas_h = canvas
    limit = tolerance * EMU_PER_PX
    found = []
    for shape_index, shape in enumerate(slide.shapes):
        for ref in _iter_refs(shape, str(shape_index)):
            box = _page_box(ref.shape, ref.group, ref.group_box)
            if box is None:
                continue
            left, top, width, height = box
            over = []
            if left < -limit:
                over.append(f"左边超出 {abs(left) / EMU_PER_PX:.0f}px")
            if left + width > canvas_w + limit:
                over.append(f"右边超出 {(left + width - canvas_w) / EMU_PER_PX:.0f}px")
            if top < -limit:
                over.append(f"顶边超出 {abs(top) / EMU_PER_PX:.0f}px")
            if not _is_nominal_text_box(ref.shape) and top + height > canvas_h + limit:
                over.append(f"底边超出 {(top + height - canvas_h) / EMU_PER_PX:.0f}px")
            if over:
                found.append(
                    Finding(
                        "越界",
                        page,
                        ref.label,
                        _shape_id(ref.shape),
                        f"{_kind(ref.shape)} @{_emu_to_px(left)},{_emu_to_px(top)} "
                        f"{_emu_to_px(width)}×{_emu_to_px(height)}：" + "、".join(over),
                    )
                )
    return found


def _source_pixels(shape) -> tuple[float, float]:
    """图片原始像素，扣掉裁剪。"""
    px_w, px_h = shape.image.size
    return (
        px_w * (1 - shape.crop_left - shape.crop_right),
        px_h * (1 - shape.crop_top - shape.crop_bottom),
    )


def check_pictures(slide, page: int, min_dpi: float, aspect_tolerance: float) -> list[Finding]:
    """图片被放大（糊）和宽高比失配（变形）。"""
    found = []
    for shape_index, shape in enumerate(slide.shapes):
        for ref in _iter_refs(shape, str(shape_index)):
            if _shape_type(ref.shape) != MSO_SHAPE_TYPE.PICTURE:
                continue
            box = _page_box(ref.shape, ref.group, ref.group_box)
            if box is None:
                continue
            _, _, width, height = box
            src_w, src_h = _source_pixels(ref.shape)
            if src_w <= 0 or src_h <= 0:
                continue
            dpi_x = src_w / (width / EMU_PER_INCH)
            dpi_y = src_h / (height / EMU_PER_INCH)
            if min(dpi_x, dpi_y) < min_dpi:
                found.append(
                    Finding(
                        "图片被放大",
                        page,
                        ref.label,
                        _shape_id(ref.shape),
                        f"原始 {src_w:.0f}×{src_h:.0f}px 显示 "
                        f"{_emu_to_px(width)}×{_emu_to_px(height)}px，"
                        f"有效 DPI {dpi_x:.0f}×{dpi_y:.0f}（低于 {min_dpi:.0f}），渲出来会糊",
                    )
                )
            shape_ratio = width / height
            source_ratio = src_w / src_h
            drift = abs(shape_ratio - source_ratio) / source_ratio
            if drift > aspect_tolerance:
                found.append(
                    Finding(
                        "图片宽高比失配",
                        page,
                        ref.label,
                        _shape_id(ref.shape),
                        f"形状比 {shape_ratio:.3f} vs 原始比 {source_ratio:.3f}，"
                        f"相差 {drift * 100:.1f}%（超过 {aspect_tolerance * 100:.0f}%），框在拉伸图",
                    )
                )
    return found


def _has_arrowhead(connector) -> bool:
    """连接线上有没有箭头；纯线条多半是装饰，不查对齐。"""
    ln = connector._element.spPr.find(qn("a:ln"))
    if ln is None:
        return False
    for tag in ("a:headEnd", "a:tailEnd"):
        end = ln.find(qn(tag))
        if end is not None and end.get("type") not in (None, "none"):
            return True
    return False


def _on_shape(x: int, y: int, box: tuple, tolerance: int) -> bool:
    """点是否落在形状的边界或中心线上。"""
    left, top, width, height = box
    right, bottom = left + width, top + height
    if not (left - tolerance <= x <= right + tolerance):
        return False
    if not (top - tolerance <= y <= bottom + tolerance):
        return False
    near_edge = (
        abs(x - left) <= tolerance
        or abs(x - right) <= tolerance
        or abs(y - top) <= tolerance
        or abs(y - bottom) <= tolerance
    )
    near_center = (
        abs(x - (left + width / 2)) <= tolerance or abs(y - (top + height / 2)) <= tolerance
    )
    return near_edge or near_center


def check_connectors(slide, page: int, tolerance: int, canvas: tuple[int, int]) -> list[Finding]:
    """带箭头的连接线，两端是否落在某个形状的边界或中心线上。"""
    tolerance_emu = tolerance * EMU_PER_PX
    targets = []
    connectors = []
    for shape_index, shape in enumerate(slide.shapes):
        for ref in _iter_refs(shape, str(shape_index)):
            if _shape_type(ref.shape) == MSO_SHAPE_TYPE.LINE:
                connectors.append(ref)
                continue
            box = _page_box(ref.shape, ref.group, ref.group_box)
            if box is None:
                continue
            # 铺满整页的底色块不算对齐目标，否则画布边缘会被当成「对齐」
            if box[2] * box[3] < 0.9 * canvas[0] * canvas[1]:
                targets.append(box)
    found = []
    for ref in connectors:
        connector = ref.shape
        if not _has_arrowhead(connector):
            continue
        for name, x, y in (
            ("起点", connector.begin_x, connector.begin_y),
            ("终点", connector.end_x, connector.end_y),
        ):
            if x is None or y is None:
                continue
            if not any(_on_shape(x, y, box, tolerance_emu) for box in targets):
                found.append(
                    Finding(
                        "连接线端点未对齐",
                        page,
                        ref.label,
                        _shape_id(connector),
                        f"{name} @{(x or 0) / EMU_PER_PX:.0f},{(y or 0) / EMU_PER_PX:.0f} "
                        f"没落在任何形状的边界或中心线上（容差 {tolerance}px）",
                    )
                )
    return found


def _style_key(run) -> tuple:
    """run 的全部呈现属性；只有这些全同才该合成一个 run。"""
    font = run.font
    color = font.color
    if color.type == MSO_COLOR_TYPE.RGB:
        color_key = f"rgb:{color.rgb}"
    elif color.type == MSO_COLOR_TYPE.SCHEME:
        color_key = f"scheme:{color.theme_color}"
    else:
        color_key = "none"
    return (
        color_key,
        font.size.pt if font.size is not None else None,
        font.name,
        font.bold,
        font.italic,
        font.underline,
        run._r.find(qn("a:rPr")) is not None
        and run._r.find(qn("a:rPr")).find(qn("a:hlinkClick")) is not None,
    )


def check_fragment_runs(slide, page: int) -> list[Finding]:
    """同一段落里相邻且样式全同的两个 run。"""
    found = []
    for shape_index, shape in enumerate(slide.shapes):
        for ref in _iter_refs(shape, str(shape_index)):
            if not ref.shape.has_text_frame:
                continue
            for paragraph in ref.shape.text_frame.paragraphs:
                for first, second in pairwise(paragraph.runs):
                    if not first.text or not second.text:
                        continue
                    if _style_key(first) == _style_key(second):
                        found.append(
                            Finding(
                                "碎片 run",
                                page,
                                ref.label,
                                _shape_id(ref.shape),
                                f"「{first.text}」与「{second.text}」颜色、字号、字体、粗细、斜体、"
                                "下划线、链接全同，可以合成一个 run",
                            )
                        )
    return found


def _page_texts(slide, page: int) -> list[tuple[str, str, str]]:
    """页上所有可搜的文字：(编号, shape_id, 文本)，含「讲」。"""
    texts = []
    for shape_index, shape in enumerate(slide.shapes):
        for label, frame in _text_frames(shape, str(shape_index)):
            if frame.text.strip():
                texts.append((label, _shape_id(shape), frame.text))
    if slide.has_notes_slide:
        notes = slide.notes_slide.notes_text_frame.text
        if notes.strip():
            texts.append(("讲", "-", notes))
    return texts


def check_banned_words(slide, page: int, words: list[str]) -> list[Finding]:
    """词表命中，逐页正文加「讲」一起搜。"""
    found = []
    for label, shape_id, text in _page_texts(slide, page):
        for word in words:
            if word in text:
                excerpt = text if len(text) <= 40 else text[:40] + "…"
                found.append(
                    Finding("术语残留", page, label, shape_id, f"命中「{word}」：{excerpt}")
                )
    return found


# --------------------------------------------------------------------------
# 整份与报告
# --------------------------------------------------------------------------


def read_word_list(path: str | Path) -> list[str]:
    """词表：一行一个词，空行和 # 开头的行跳过。"""
    source = Path(path)
    if not source.is_file():
        raise EditError(f"找不到词表：{source}")
    words = []
    for line in source.read_text(encoding="utf-8").splitlines():
        word = line.strip()
        if word and not word.startswith("#"):
            words.append(word)
    if not words:
        raise EditError(f"词表是空的：{source}")
    return words


def check_deck(
    path: str | Path,
    pages: list[int] | None = None,
    words: list[str] | None = None,
    overflow_px: int = 0,
    min_dpi: float = 96,
    aspect_tolerance: float = 0.01,
    align_tolerance: int = 2,
) -> list[Finding]:
    """跑完所有检查项，返回全部命中。"""
    source = Path(path)
    if not source.is_file():
        raise EditError(f"找不到文件：{source}")
    presentation = Presentation(str(source))
    total = len(presentation.slides)
    wanted = list(range(total))
    for page in pages or []:
        if not 1 <= page <= total:
            raise EditError(f"没有第 {page} 页：这份 deck 共 {total} 页")
    if pages:
        wanted = sorted({page - 1 for page in pages})

    canvas = (presentation.slide_width, presentation.slide_height)
    found = []
    for index in wanted:
        slide = presentation.slides[index]
        page = index + 1
        found += check_bounds(slide, page, canvas, overflow_px)
        found += check_pictures(slide, page, min_dpi, aspect_tolerance)
        found += check_connectors(slide, page, align_tolerance, canvas)
        found += check_fragment_runs(slide, page)
        if words:
            found += check_banned_words(slide, page, words)
    return found


def format_report(path: str | Path, findings: list[Finding], checked_pages: int) -> str:
    """按检查项分组的报告。"""
    lines = [f"{Path(path).name}  检查了 {checked_pages} 页"]
    if not findings:
        lines.append("没有发现问题")
        return "\n".join(lines)
    for check in CHECKS:
        hits = [finding for finding in findings if finding.check == check]
        if not hits:
            continue
        lines.append(f"## {check}（{len(hits)} 处）")
        lines += [finding.line() for finding in hits]
    lines.append(f"共 {len(findings)} 处")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="交付前检查：只读 pptx，输出报告，不改文件")
    parser.add_argument("pptx")
    parser.add_argument("--page", type=int, action="append", default=[], help="只查这一页，可重复")
    parser.add_argument("--banned-words", help="禁用词表文件，一行一个词")
    parser.add_argument("--overflow-px", type=int, default=0, help="越界容差 px（默认 0）")
    parser.add_argument("--min-dpi", type=float, default=96, help="图片有效 DPI 下限（默认 96）")
    parser.add_argument(
        "--aspect-tolerance", type=float, default=0.01, help="宽高比失配容差（默认 0.01）"
    )
    parser.add_argument(
        "--align-tolerance", type=int, default=2, help="连接线对齐容差 px（默认 2）"
    )
    parser.add_argument("--fail-on-hit", action="store_true", help="有命中时退出码非 0")
    args = parser.parse_args(argv)

    try:
        words = read_word_list(Path(args.banned_words)) if args.banned_words else None
        path = Path(args.pptx)
        findings = check_deck(
            path,
            args.page,
            words,
            args.overflow_px,
            args.min_dpi,
            args.aspect_tolerance,
            args.align_tolerance,
        )
        checked = len(args.page) or len(Presentation(str(path)).slides)
        print(format_report(path, findings, checked))
    except EditError as exc:
        print(f"检查失败：{exc}", file=sys.stderr)
        return EXIT_ERROR
    if findings and args.fail_on_hit:
        return EXIT_HITS
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
