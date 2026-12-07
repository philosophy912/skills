from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_DIR / "scripts"
LOADER = SCRIPTS / "pptxgen_loader.mjs"


def node_probe(body: str):
    return subprocess.run(
        ["node", "--input-type=module", "-e", body],
        capture_output=True,
        text=True,
        timeout=30,
    )


def pptxgenjs_ready() -> bool:
    if (SKILL_DIR / "node_modules" / "pptxgenjs").is_dir():
        return True
    loader_uri = LOADER.as_uri()
    result = node_probe(f"import {{ locate }} from '{loader_uri}'; process.exit(locate() ? 0 : 1);")
    return result.returncode == 0


pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="没装 node，跳过")


def test_ensure_deps_exits_zero_when_ready():
    """已经能解析到 pptxgenjs 时，脚本直接退出 0，不碰 npm。"""
    if not pptxgenjs_ready():
        pytest.skip("没装 pptxgenjs，脚本会真去装，需要网络，跳过")

    result = subprocess.run(
        ["node", str(SCRIPTS / "ensure_deps.mjs")],
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert "pptxgenjs" in result.stdout


def test_locate_finds_pptxgenjs():
    """loader 要能在本地或全局找到 pptxgenjs。"""
    if not pptxgenjs_ready():
        pytest.skip("没装 pptxgenjs，跳过")

    loader_uri = LOADER.as_uri()
    result = node_probe(f"import {{ locate }} from '{loader_uri}'; console.log(locate() ?? '');")

    assert result.returncode == 0, result.stderr
    assert "pptxgenjs" in result.stdout


def test_load_returns_constructor():
    """load() 要给出 pptxgenjs 的构造器，能真的建一份 deck。"""
    if not pptxgenjs_ready():
        pytest.skip("没装 pptxgenjs，跳过")

    loader_uri = LOADER.as_uri()
    result = node_probe(
        f"import {{ load }} from '{loader_uri}';"
        "const P = await load();"
        "const p = new P();"
        "console.log(typeof p.addSlide, p.shapes.LINE);"
    )

    assert result.returncode == 0, result.stderr
    assert "function line" in result.stdout
