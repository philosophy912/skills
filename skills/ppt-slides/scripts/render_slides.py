#!/usr/bin/env python3
"""把 .pptx 渲染成逐页 PNG，用于改稿时的视觉核对。"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EMU_PER_INCH = 914400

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


def pdf_to_pngs(pdf: Path, outdir: Path, dpi: int, prefix: str) -> list[Path]:
    """用 pdftoppm 把 pdf 转成逐页 png。"""
    pdftoppm = find_tool("pdftoppm")
    subprocess.run(
        [pdftoppm, "-png", "-r", str(dpi), str(pdf), str(outdir / prefix)],
        check=True,
        capture_output=True,
    )
    return sorted(outdir.glob(f"{prefix}-*.png"))


def renumber(pngs: list[Path], prefix: str) -> list[Path]:
    """把页码统一补零成两位，页序稳定，方便逐页引用。"""
    numbered = []
    for index, png in enumerate(pngs, start=1):
        target = png.with_name(f"{prefix}-{index:02d}.png")
        if png != target:
            png.replace(target)
        numbered.append(target)
    return numbered


def clean_stale(outdir: Path, prefix: str) -> None:
    """清掉上一轮留下的旧页图，避免页数变少时看到过期文件。"""
    for old in outdir.glob(f"{prefix}-*.png"):
        old.unlink()


def render(pptx: Path, outdir: Path, dpi: int = 96, prefix: str = "page") -> list[Path]:
    """渲染 pptx 的每一页，返回写出的 png 路径（按页序）。"""
    if not pptx.is_file():
        raise RenderError(f"没有这个文件：{pptx}")
    outdir.mkdir(parents=True, exist_ok=True)
    clean_stale(outdir, prefix)
    with tempfile.TemporaryDirectory() as td:
        pdf = convert_to_pdf(pptx, Path(td))
        pngs = pdf_to_pngs(pdf, outdir, dpi, prefix)
    if not pngs:
        raise RenderError("没有渲染出任何页面")
    return renumber(pngs, prefix)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把 pptx 渲染成逐页 PNG")
    parser.add_argument("pptx", help="要渲染的 .pptx")
    parser.add_argument("--outdir", default="preview", help="png 输出目录（默认 preview）")
    parser.add_argument("--dpi", type=int, default=96, help="渲染分辨率（默认 96）")
    parser.add_argument("--prefix", default="page", help="文件名前缀（默认 page）")
    args = parser.parse_args(argv)

    try:
        pngs = render(Path(args.pptx).resolve(), Path(args.outdir).resolve(), args.dpi, args.prefix)
    except RenderError as exc:
        print(f"渲染失败：{exc}", file=sys.stderr)
        return EXIT_NO_TOOL if "找不到" in str(exc) else EXIT_ERROR
    except subprocess.CalledProcessError as exc:
        print(f"渲染失败：{exc.stderr.decode('utf-8', 'replace').strip()}", file=sys.stderr)
        return EXIT_ERROR

    for png in pngs:
        print(png)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
