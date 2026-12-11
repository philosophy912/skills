from __future__ import annotations

import json
import re
from pathlib import Path

import setup_memory as sm

CATEGORIES = ["用户画像", "协作方式", "工具与环境", "领域知识", "决策记录", "其他"]


def slug_for(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def make_store(home: Path) -> Path:
    store = home / ".philosophy" / "agent-memory"
    (store / "entries").mkdir(parents=True)
    (store / "index").mkdir()
    (store / "archive").mkdir()
    (store / "config.json").write_text(
        json.dumps({"version": 1, "categories": CATEGORIES}, ensure_ascii=False),
        encoding="utf-8",
    )
    (store / "MEMORY.md").write_text("# 记忆库\n", encoding="utf-8")
    return store


def legacy_entry(
    name: str, description: str, kind: str, body: str = "正文内容足够长的一段话"
) -> str:
    return (
        "---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        "metadata:\n"
        "  node_type: memory\n"
        f"  type: {kind}\n"
        "  modified: 2026-11-01\n"
        "---\n\n"
        f"{body}\n"
    )


def make_claude_home(
    home: Path,
    project: Path,
    slug: str,
    entries: list[str],
    *,
    transcript: bool = True,
) -> Path:
    claude_home = home / "claude-home"
    project_dir = claude_home / ".claude" / "projects" / slug
    memory_dir = project_dir / "memory"
    memory_dir.mkdir(parents=True)
    if transcript:
        (project_dir / "session.jsonl").write_text(
            json.dumps({"cwd": str(project)}) + "\n", encoding="utf-8"
        )
    for index, text in enumerate(entries):
        (memory_dir / f"entry-{index}.md").write_text(text, encoding="utf-8")
    (memory_dir / "MEMORY.md").write_text("# 索引\n", encoding="utf-8")
    return claude_home


def run(capsys, argv: list[str]) -> tuple[int, dict]:
    code = sm.main(argv)
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip().startswith("{") else {}


def test_import_maps_types_and_skips_project_entries(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home,
        project,
        "-tmp-work-demo",
        [
            legacy_entry("feedback_edit_scope", "引用文件不等于授权修改", "feedback"),
            legacy_entry("user_language", "偏好简体中文", "user"),
            legacy_entry("ref_handbook", "手册在内部站点", "reference"),
            legacy_entry("proj_detail", "项目特有细节", "project"),
        ],
    )

    code, report = run(
        capsys,
        [
            "import-claude",
            "--path",
            str(store),
            "--claude-home",
            str(claude_home),
            "--json",
        ],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 3
    entries = sorted((store / "entries").glob("*.md"))
    assert len(entries) == 3
    texts = {path.read_text(encoding="utf-8") for path in entries}
    assert any("category: 协作方式" in text for text in texts)
    assert any("category: 用户画像" in text for text in texts)
    assert any("category: 领域知识" in text for text in texts)
    assert (store / "REVIEW.md").is_file()
    assert "1." in (store / "REVIEW.md").read_text(encoding="utf-8")


def test_import_dry_run_writes_nothing(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home, project, "-tmp-work-demo", [legacy_entry("a", "描述甲", "feedback")]
    )

    code, report = run(
        capsys,
        [
            "import-claude",
            "--path",
            str(store),
            "--claude-home",
            str(claude_home),
            "--dry-run",
            "--json",
        ],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 1
    assert list((store / "entries").glob("*.md")) == []
    assert not (store / "REVIEW.md").exists()


def test_import_skips_missing_project_and_credentials(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "gone"
    claude_home = make_claude_home(
        home,
        project,
        "-tmp-work-gone",
        [
            legacy_entry("secret_note", "gerrit token 在这里", "reference"),
            legacy_entry("fine", "正常条目", "feedback"),
        ],
    )

    code, report = run(
        capsys,
        [
            "import-claude",
            "--path",
            str(store),
            "--claude-home",
            str(claude_home),
            "--json",
        ],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 0
    reasons = " ".join(item["reason"] for item in report["skipped"])
    assert "项目目录" in reasons or "凭据" in reasons


def test_import_falls_back_to_project_registry(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo2"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home,
        project,
        slug_for(project),
        [legacy_entry("a", "描述甲", "feedback")],
        transcript=False,
    )
    (claude_home / ".claude.json").write_text(
        json.dumps({"projects": {str(project): {}}}), encoding="utf-8"
    )

    code, report = run(
        capsys,
        [
            "import-claude",
            "--path",
            str(store),
            "--claude-home",
            str(claude_home),
            "--json",
        ],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 1


def test_import_merges_near_duplicate_descriptions(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home,
        project,
        "-tmp-work-demo",
        [
            legacy_entry("a", "引用文件不等于授权修改", "feedback"),
            legacy_entry("b", "引用文件不等于授权修改。", "feedback"),
        ],
    )

    code, report = run(
        capsys,
        [
            "import-claude",
            "--path",
            str(store),
            "--claude-home",
            str(claude_home),
            "--json",
        ],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 1
    assert len(list((store / "entries").glob("*.md"))) == 1


def test_import_skips_unknown_type_and_short_body(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home,
        project,
        "-tmp-work-demo",
        [
            legacy_entry("odd", "未知类型", "weird"),
            legacy_entry("tiny", "太短", "feedback", body="短"),
        ],
    )

    code, report = run(
        capsys,
        ["import-claude", "--path", str(store), "--claude-home", str(claude_home), "--json"],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 0
    reasons = " ".join(item["reason"] for item in report["skipped"])
    assert "未知类型" in reasons
    assert "过短" in reasons


def test_import_falls_back_to_misc_category(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = home / ".philosophy" / "agent-memory"
    (store / "entries").mkdir(parents=True)
    (store / "index").mkdir()
    (store / "config.json").write_text(
        json.dumps({"version": 1, "categories": ["甲", "其他"]}, ensure_ascii=False),
        encoding="utf-8",
    )
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home, project, "-tmp-work-demo", [legacy_entry("a", "描述甲", "feedback")]
    )

    code, report = run(
        capsys,
        ["import-claude", "--path", str(store), "--claude-home", str(claude_home), "--json"],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 1
    entry = next((store / "entries").glob("*.md")).read_text(encoding="utf-8")
    assert "category: 其他" in entry


def test_import_avoids_name_collision(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    (store / "entries" / "a.md").write_text("已有条目\n", encoding="utf-8")
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home, project, "-tmp-work-demo", [legacy_entry("a", "另一个描述", "feedback")]
    )

    code, _report = run(
        capsys,
        ["import-claude", "--path", str(store), "--claude-home", str(claude_home), "--json"],
    )

    assert code == sm.EXIT_OK
    assert (store / "entries" / "a-2.md").is_file()


def test_import_human_output(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home, project, "-tmp-work-demo", [legacy_entry("a", "描述甲", "feedback")]
    )

    code = sm.main(["import-claude", "--path", str(store), "--claude-home", str(claude_home)])
    out = capsys.readouterr().out

    assert code == sm.EXIT_OK
    assert "已导入: 1" in out
    assert "审核清单" in out


def test_import_skips_unknown_project_path(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    claude_home = make_claude_home(
        home,
        tmp_path / "nowhere",
        "-unknown-project",
        [legacy_entry("a", "描述甲", "feedback")],
        transcript=False,
    )

    code, report = run(
        capsys,
        ["import-claude", "--path", str(store), "--claude-home", str(claude_home), "--json"],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 0
    assert any("无法确定项目路径" in item["reason"] for item in report["skipped"])


def test_import_human_output_lists_skipped_entries(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home,
        project,
        "-tmp-work-demo",
        [
            legacy_entry("good", "描述甲", "feedback"),
            legacy_entry("proj", "项目细节", "project"),
        ],
    )

    code = sm.main(["import-claude", "--path", str(store), "--claude-home", str(claude_home)])
    out = capsys.readouterr().out

    assert code == sm.EXIT_OK
    assert "[跳过]" in out


def test_import_dry_run_reports_no_review_file(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    project = tmp_path / "work" / "demo"
    project.mkdir(parents=True)
    claude_home = make_claude_home(
        home, project, "-tmp-work-demo", [legacy_entry("a", "描述甲", "feedback")]
    )

    code, report = run(
        capsys,
        [
            "import-claude",
            "--path",
            str(store),
            "--claude-home",
            str(claude_home),
            "--dry-run",
            "--json",
        ],
    )

    assert code == sm.EXIT_OK
    assert report["review"] is None
    assert report["next"] is None


def test_import_falls_back_to_registry_when_transcript_path_gone(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    store = make_store(home)
    real_project = tmp_path / "work" / "real"
    real_project.mkdir(parents=True)
    claude_home = make_claude_home(
        home,
        tmp_path / "work" / "deleted",
        slug_for(real_project),
        [legacy_entry("a", "描述甲", "feedback")],
    )
    (claude_home / ".claude.json").write_text(
        json.dumps({"projects": {str(real_project): {}}}), encoding="utf-8"
    )

    code, report = run(
        capsys,
        ["import-claude", "--path", str(store), "--claude-home", str(claude_home), "--json"],
    )

    assert code == sm.EXIT_OK
    assert report["imported"] == 1
