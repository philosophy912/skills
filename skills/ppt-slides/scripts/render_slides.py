#!/usr/bin/env python3
"""把 .pptx 渲染成逐页 PNG，用于改稿时的视觉核对。

默认整份渲染。带 `--pages` 时只渲指定页——PDF 那一步仍要整份转（soffice 不支持单页），
省下的是 PNG 光栅化，实测 38 页全量约 5 秒、单页约 2 秒。
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_NO_TOOL = 2


class RenderError(RuntimeError):
    """无法继续的错误。"""


def find_tool(name: str) -> str:
    """在 PATH 里找可执行文件，找不到就报错退出。"""
    path = shutil.which(name)
    if not path:
        raise RenderError(
            f"找不到 {name}。渲染 pptx 需要 LibreOffice（soffice）与 poppler（pdftoppm）。"
        )
    return path


def convert_to_pdf(pptx: Path, workdir: Path) -> Path:
    """用 LibreOffice 把 pptx 转成 pdf。"""
    soffice = find_tool("soffice")
    subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(workdir), str(pptx)],
        check=True,
        capture_output=True,
    )
    pdf = workdir / (pptx.stem + ".pdf")
    if not pdf.is_file():
        raise RenderError(f"LibreOffice 没有产出 {pdf.name}")
    return pdf


def parse_pages(spec: str) -> list[int]:
    """把 `23,31` 或 `20-25`（可混用）解析成排好序的页号，从 1 起。"""
    pages: set[int] = set()
    for part in spec.split(","):
        item = part.strip()
        if not item:
            continue
        first, _, last = item.partition("-")
        try:
            start = int(first)
            end = int(last) if last else start
        except ValueError:
            raise RenderError(f"--pages 应是页号或区间，收到 {item}") from None
        if start < 1 or end < start:
            raise RenderError(f"--pages 的区间要从 1 起且从小到大，收到 {item}")
        pages.update(range(start, end + 1))
    if not pages:
        raise RenderError(f"--pages 是空的：{spec}")
    return sorted(pages)


def page_ranges(pages: list[int]) -> list[tuple[int, int]]:
    """连续的页合并成一段，少调几次 pdftoppm。"""
    ranges: list[tuple[int, int]] = []
    for page in pages:
        if ranges and page == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], page)
        else:
            ranges.append((page, page))
    return ranges


def _page_of(png: Path) -> int | None:
    """从文件名里读页号；不是数字就返回 None。"""
    tail = png.stem.rsplit("-", 1)[-1]
    return int(tail) if tail.isdigit() else None


def pdf_to_pngs(
    pdf: Path, outdir: Path, dpi: int, prefix: str, pages: list[int] | None = None
) -> list[Path]:
    """用 pdftoppm 把 pdf 转成逐页 png。pages 为 None 时转全部页。"""
    pdftoppm = find_tool("pdftoppm")
    base = [pdftoppm, "-png", "-r", str(dpi)]
    if pages is None:
        subprocess.run([*base, str(pdf), str(outdir / prefix)], check=True, capture_output=True)
    else:
        for first, last in page_ranges(pages):
            subprocess.run(
                [*base, "-f", str(first), "-l", str(last), str(pdf), str(outdir / prefix)],
                check=True,
                capture_output=True,
            )
    pngs = sorted(outdir.glob(f"{prefix}-*.png"))
    if pages is not None:
        wanted = set(pages)
        pngs = [png for png in pngs if _page_of(png) in wanted]
    return pngs


def renumber(pngs: list[Path], prefix: str) -> list[Path]:
    """把页码统一补零成两位，页序稳定，方便逐页引用。"""
    numbered = []
    for png in pngs:
        page = _page_of(png)
        if page is None:
            continue
        target = png.with_name(f"{prefix}-{page:02d}.png")
        if png != target:
            png.replace(target)
        numbered.append(target)
    return numbered


def clean_stale(outdir: Path, prefix: str) -> None:
    """清掉上一轮留下的旧页图，避免页数变少时看到过期文件。"""
    for old in outdir.glob(f"{prefix}-*.png"):
        old.unlink()


def render(
    pptx: Path,
    outdir: Path,
    dpi: int = 96,
    prefix: str = "page",
    pages: list[int] | None = None,
) -> list[Path]:
    """渲染 pptx 的指定页（默认全部），返回写出的 png 路径（按页序）。

    带 pages 时不清空 outdir：目录里其余页的图是之前渲的，留着对照。
    """
    if not pptx.is_file():
        raise RenderError(f"没有这个文件：{pptx}")
    outdir.mkdir(parents=True, exist_ok=True)
    if pages is None:
        clean_stale(outdir, prefix)
    with tempfile.TemporaryDirectory() as td:
        pdf = convert_to_pdf(pptx, Path(td))
        pngs = pdf_to_pngs(pdf, outdir, dpi, prefix, pages)
    if not pngs:
        raise RenderError("没有渲染出任何页面")
    return renumber(pngs, prefix)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把 pptx 渲染成逐页 PNG")
    parser.add_argument("pptx", help="要渲染的 .pptx")
    parser.add_argument("--outdir", default="preview", help="png 输出目录（默认 preview）")
    parser.add_argument("--dpi", type=int, default=96, help="渲染分辨率（默认 96）")
    parser.add_argument("--prefix", default="page", help="文件名前缀（默认 page）")
    parser.add_argument("--pages", help="只渲这些页，如 23 或 23,31 或 20-25；省略则渲全部页")
    args = parser.parse_args(argv)

    try:
        pages = parse_pages(args.pages) if args.pages else None
        pngs = render(
            Path(args.pptx).resolve(), Path(args.outdir).resolve(), args.dpi, args.prefix, pages
        )
    except RenderError as exc:
        print(f"渲染失败：{exc}", file=sys.stderr)
        return EXIT_NO_TOOL if "找不到" in str(exc) else EXIT_ERROR
    except subprocess.CalledProcessError as exc:
        print(f"渲染失败：{exc.stderr.decode('utf-8', 'replace').strip()}", file=sys.stderr)
        return EXIT_ERROR

    for png in pngs:
        print(png)
    if pages is not None:
        print(
            f"本次只渲了第 {'、'.join(str(page) for page in pages)} 页；目录里其余 png 是之前渲的"
        )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
