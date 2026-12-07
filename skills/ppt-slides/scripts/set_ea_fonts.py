#!/usr/bin/env python3
"""把 run 的东亚字体（<a:ea>）设成真正有中文字形的字体。

PptxGenJS 的 fontFace 会把同一个字体名同时写进 <a:latin> 和 <a:ea>。问题在于
Georgia、Arial Black、Menlo 这些西文字体**本身没有中文字形**——<a:ea> 指着它们，
中文就渲染成豆腐块（实测 Menlo 和 Arial Black 会，Georgia 会回退到系统字体）。
靠渲染器回退不可靠：回退到什么字体、换台机器还回不回退，都不归你管。

这个脚本把 <a:ea> 统一改成有中文字形的字体，<a:latin> 保持不动。于是
「Georgia 标题 + 中文」能正常显示，中文是黑体、西文是 Georgia，
而且 Windows 和 macOS 上是同一套，不靠回退。

用法：

    python3 set_ea_fonts.py <deck.pptx> --cjk SimHei --in-place
    python3 set_ea_fonts.py <deck.pptx> --cjk SimHei --out <新文件>
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.oxml.ns import qn

CJK_RE = re.compile(
    "["
    "⺀-鿿"  # CJK 部首、统一表意文字
    "豈-﫿"  # CJK 兼容表意文字
    "　-〿"  # CJK 标点
    "＀-￯"  # 全角字符
    "㄀-ㄯ"  # 注音符号
    "㈀-㋿"  # 带圈字符
    "]"
)

EXIT_OK = 0
EXIT_ERROR = 1


def has_cjk(text: str) -> bool:
    """文本里有没有中日韩字符。"""
    return bool(CJK_RE.search(text))


def set_ea_font(run, typeface: str) -> bool:
    """给 run 补一个 <a:ea>，或者改掉已有的。返回有没有动。"""
    rpr = run.font._rPr
    if rpr is None:
        return False
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        from pptx.oxml.xmlchemy import OxmlElement

        ea = OxmlElement("a:ea")
        rpr.insert_element_before(ea, "a:cs", "a:sym", "a:hlinkClick", "a:hlinkMouseOver")
    if ea.get("typeface") == typeface:
        return False
    ea.set("typeface", typeface)
    return True


def iter_text_frames(shape):
    """形状里所有文字框，包括组合里的和表格单元格里的。"""
    if hasattr(shape, "shapes"):  # 组合
        for member in shape.shapes:
            yield from iter_text_frames(member)
        return
    if getattr(shape, "has_text_frame", False):
        yield shape.text_frame
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                yield cell.text_frame


def apply_cjk_font(path: Path, cjk_font: str) -> tuple[int, int]:
    """把 deck 里所有 run 的东亚字体设成 cjk_font。返回（改动数，总 run 数）。"""
    return apply_cjk_fonts(path, [cjk_font])


def apply_cjk_fonts(path: Path, per_slide: list[str]) -> tuple[int, int]:
    """按页设东亚字体。

    per_slide 只有一个值时，全篇都用它；多个值时按页序一一对应。
    """
    presentation = Presentation(str(path))
    changed = 0
    total = 0
    for index, slide in enumerate(presentation.slides):
        if len(per_slide) == 1:
            typeface = per_slide[0]
        elif index < len(per_slide):
            typeface = per_slide[index]
        else:
            continue
        for shape in slide.shapes:
            for frame in iter_text_frames(shape):
                for paragraph in frame.paragraphs:
                    for run in paragraph.runs:
                        total += 1
                        if set_ea_font(run, typeface):
                            changed += 1
    presentation.save(str(path))
    return changed, total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把 run 的东亚字体设成中文字体")
    parser.add_argument("pptx", help="pptx 文件")
    parser.add_argument("--cjk", required=True, help="中文字体名，如 SimHei；逗号分隔则按页序对应")
    parser.add_argument("--in-place", action="store_true", help="直接改原文件")
    parser.add_argument("--out", help="改到另一个文件")
    args = parser.parse_args(argv)

    source = Path(args.pptx)
    if not source.is_file():
        print(f"没有这个文件：{source}", file=sys.stderr)
        return EXIT_ERROR
    if not args.in_place and not args.out:
        print("要改原文件加 --in-place，或用 --out 指定新文件", file=sys.stderr)
        return EXIT_ERROR

    target = Path(args.out) if args.out else source
    if args.out:
        target.write_bytes(source.read_bytes())

    try:
        changed, total = apply_cjk_fonts(target, args.cjk.split(","))
    except Exception as exc:
        print(f"改东亚字体失败：{exc}", file=sys.stderr)
        return EXIT_ERROR

    print(f"{target}（{total} 个 run，改了 {changed} 个）")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
