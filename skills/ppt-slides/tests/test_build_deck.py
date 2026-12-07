from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from pptx import Presentation

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_DIR / "scripts"
TEMPLATES = SKILL_DIR / "templates"

PAGE_ONE = """export function draw(slide, t, ctx) {
  ctx.layouts.bullets(slide, t, { title: '标题一', items: ['第一条'] });
}
export const notes = '这一页讲什么。';
"""

PAGE_TWO = """export function draw(slide, t, ctx) {
  ctx.layouts.bullets(slide, t, { title: '标题二', items: ['第二条'] });
}
export const notes = '第二页讲什么。';
"""


def pptxgenjs_ready() -> bool:
    """本地装了或者全局装了就算能跑。都没有就跳过。"""
    if (SKILL_DIR / "node_modules" / "pptxgenjs").is_dir():
        return True
    loader = SCRIPTS / "pptxgen_loader.mjs"
    probe = f"import {{ locate }} from '{loader}';process.exit(locate() ? 0 : 1);"
    result = subprocess.run(
        ["node", "--input-type=module", "-e", probe],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result.returncode == 0


pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or not pptxgenjs_ready(),
    reason="没装 node 或没装 pptxgenjs，跳过",
)


def make_workdir(tmp_path: Path, pages: list[tuple[str, str]]) -> Path:
    workdir = tmp_path / "deck"
    (workdir / "slides").mkdir(parents=True)
    shutil.copy(TEMPLATES / "theme.mjs", workdir / "theme.mjs")
    shutil.copy(TEMPLATES / "layouts.mjs", workdir / "layouts.mjs")
    for name, source in pages:
        (workdir / "slides" / name).write_text(source, encoding="utf-8")
    return workdir


def run_build(workdir: Path, out: Path, only: str | None = None):
    command = [
        "node",
        str(SCRIPTS / "build_deck.mjs"),
        "--workdir",
        str(workdir),
        "--out",
        str(out),
    ]
    if only:
        command += ["--only", only]
    return subprocess.run(command, capture_output=True, text=True, timeout=30)


def slide_texts(path: Path) -> list[str]:
    presentation = Presentation(str(path))
    texts = []
    for slide in presentation.slides:
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
        texts.append(" ".join(parts))
    return texts


def test_build_single_page(tmp_path):
    workdir = make_workdir(tmp_path, [("01-test.mjs", PAGE_ONE)])
    out = tmp_path / "slide-01.pptx"

    result = run_build(workdir, out, only="01")

    assert result.returncode == 0, result.stderr
    assert out.is_file()

    presentation = Presentation(str(out))
    assert len(presentation.slides) == 1
    assert presentation.slide_width == 1280 * 9525
    assert presentation.slide_height == 720 * 9525
    slide = presentation.slides[0]
    assert slide.notes_slide.notes_text_frame.text == "这一页讲什么。"
    assert "标题一" in slide_texts(out)[0]


def test_build_pages_follow_filename_order(tmp_path):
    workdir = make_workdir(
        tmp_path,
        [("01-first.mjs", PAGE_ONE), ("02-second.mjs", PAGE_TWO)],
    )
    out = tmp_path / "deck.pptx"

    result = run_build(workdir, out)

    assert result.returncode == 0, result.stderr
    texts = slide_texts(out)
    assert len(texts) == 2
    assert "标题一" in texts[0]
    assert "标题二" in texts[1]


def test_build_unknown_only_fails(tmp_path):
    workdir = make_workdir(tmp_path, [("01-test.mjs", PAGE_ONE)])
    out = tmp_path / "slide-99.pptx"

    result = run_build(workdir, out, only="99")

    assert result.returncode == 1
    assert "99" in result.stderr
    assert not out.exists()


def test_build_missing_workdir_fails(tmp_path):
    out = tmp_path / "deck.pptx"

    result = run_build(tmp_path / "nope", out)

    assert result.returncode == 1
    assert "theme.mjs" in result.stderr
    assert not out.exists()


def test_build_missing_slides_dir_fails(tmp_path):
    workdir = tmp_path / "deck"
    workdir.mkdir()
    shutil.copy(TEMPLATES / "theme.mjs", workdir / "theme.mjs")
    shutil.copy(TEMPLATES / "layouts.mjs", workdir / "layouts.mjs")
    out = tmp_path / "deck.pptx"

    result = run_build(workdir, out)

    assert result.returncode == 1
    assert "slides" in result.stderr
    assert not out.exists()


def test_build_unknown_argument_fails(tmp_path):
    workdir = make_workdir(tmp_path, [("01-test.mjs", PAGE_ONE)])
    out = tmp_path / "deck.pptx"

    result = subprocess.run(
        [
            "node",
            str(SCRIPTS / "build_deck.mjs"),
            "--workdir",
            str(workdir),
            "--out",
            str(out),
            "--wat",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 1
    assert "不认识的参数" in result.stderr
