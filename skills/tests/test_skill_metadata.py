"""SKILL.md frontmatter 与 agents/openai.yaml 的元数据一致性检查。

两个来源各自驱动一个 agent 平台（Claude Code / Codex）的调用策略，
漂移会导致 Codex 自动触发本该只由用户唤起的技能（或反之）。
openai.yaml 结构固定，用正则解析，不引第三方依赖。
"""

import re
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent.parent

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---", re.DOTALL)


def frontmatter_field(skill_md: Path, field: str) -> str | None:
    match = FRONTMATTER_RE.match(skill_md.read_text(encoding="utf-8"))
    assert match, f"{skill_md} 缺 frontmatter"
    field_re = re.compile(rf"^{field}:\s*(.+?)\s*$", re.MULTILINE)
    found = field_re.search(match.group(1))
    return found.group(1).strip() if found else None


def yaml_field(yaml_path: Path, field: str) -> str | None:
    assert yaml_path.exists(), f"{yaml_path} 不存在"
    field_re = re.compile(rf"^\s*{field}:\s*(.+?)\s*$", re.MULTILINE)
    found = field_re.search(yaml_path.read_text(encoding="utf-8"))
    return found.group(1).strip() if found else None


def skill_dirs():
    return sorted(p for p in SKILLS_DIR.iterdir() if (p / "SKILL.md").is_file())


def test_every_skill_has_openai_yaml():
    for d in skill_dirs():
        assert (d / "agents" / "openai.yaml").is_file(), f"{d.name} 缺 agents/openai.yaml"


def test_name_consistent():
    for d in skill_dirs():
        assert yaml_field(d / "agents" / "openai.yaml", "display_name"), d.name
        assert frontmatter_field(d / "SKILL.md", "name") == d.name, d.name


def test_invocation_policy_consistent():
    """disable-model-invocation: true ⇔ allow_implicit_invocation: false。"""
    for d in skill_dirs():
        md_disabled = frontmatter_field(d / "SKILL.md", "disable-model-invocation")
        yaml_allow = yaml_field(d / "agents" / "openai.yaml", "allow_implicit_invocation")
        assert yaml_allow in ("true", "false"), f"{d.name}: allow_implicit_invocation 缺失或非法"
        assert (md_disabled == "true") != (yaml_allow == "true"), (
            f"{d.name}: SKILL.md disable-model-invocation={md_disabled} 与 "
            f"openai.yaml allow_implicit_invocation={yaml_allow} 矛盾"
        )
