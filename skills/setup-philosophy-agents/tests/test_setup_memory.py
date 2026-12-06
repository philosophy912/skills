from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import setup_memory as sm


def run_json(capsys, argv: list[str], home: Path) -> tuple[int, dict]:
    code = sm.main(argv, home=home)
    captured = capsys.readouterr()
    return code, json.loads(captured.out)


def store(home: Path) -> Path:
    return home / ".philosophy" / "agent-memory"


def test_install_creates_store_skeleton(tmp_path, capsys):
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["ok"] is True
    assert report["changed"] is True
    root = store(home)
    for name in ("MEMORY.md", "README.md", "config.json"):
        assert (root / name).is_file()
    for name in ("index", "entries", "archive"):
        assert (root / name).is_dir()
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    assert config["categories"] == sm.DEFAULT_CATEGORIES
    assert config["read_policy"] == "category-directory"
    index_text = (root / "MEMORY.md").read_text(encoding="utf-8")
    for category in sm.DEFAULT_CATEGORIES:
        assert category in index_text


def test_install_is_idempotent(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--json"], home)

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["changed"] is False
    assert all(item["action"] == "unchanged" for item in report["results"])


def test_install_dry_run_writes_nothing(tmp_path, capsys):
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--dry-run", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["dry_run"] is True
    assert report["changed"] is False
    assert not store(home).exists()
    assert not (home / ".agents" / "LOCAL.md").exists()


def test_install_keeps_existing_content_without_force(tmp_path, capsys):
    home = tmp_path / "home"
    root = store(home)
    root.mkdir(parents=True)
    (root / "MEMORY.md").write_text("用户手写的内容\n", encoding="utf-8")

    code, _ = run_json(capsys, ["install", "--json"], home)
    assert code == sm.EXIT_OK
    assert (root / "MEMORY.md").read_text(encoding="utf-8") == "用户手写的内容\n"

    code, report = run_json(capsys, ["install", "--force", "--json"], home)
    assert code == sm.EXIT_OK
    assert "用户手写的内容" not in (root / "MEMORY.md").read_text(encoding="utf-8")
    backed_up = list(root.glob("MEMORY.md.bak.*"))
    assert len(backed_up) == 1
    assert "用户手写的内容" in backed_up[0].read_text(encoding="utf-8")
    assert report["changed"] is True


@pytest.mark.parametrize("custom", ["mem-store", "nested/dir/memory"])
def test_install_honours_custom_path(tmp_path, capsys, custom):
    home = tmp_path / "home"
    target = home / custom

    code, report = run_json(capsys, ["install", "--path", str(target), "--json"], home)

    assert code == sm.EXIT_OK
    assert report["store"] == str(target)
    assert (target / "MEMORY.md").is_file()
    assert (home / ".philosophy").exists() is False


BLOCK_BEGIN = "<!-- memory:begin -->"
BLOCK_END = "<!-- memory:end -->"


def local_file(home: Path) -> Path:
    return home / ".agents" / "LOCAL.md"


def test_install_registers_path_in_local_rules(tmp_path, capsys):
    home = tmp_path / "home"
    local = local_file(home)
    local.parent.mkdir(parents=True)
    original = "# 本机专属规则\n\n## 私有 skill 包\n\n- /opt/skills\n"
    local.write_text(original, encoding="utf-8")

    code, report = run_json(capsys, ["install", "--no-link", "--json"], home)

    assert code == sm.EXIT_OK
    text = local.read_text(encoding="utf-8")
    assert original in text
    assert BLOCK_BEGIN in text and BLOCK_END in text
    assert str(store(home)) in text
    assert report["local"]["action"] in ("created", "updated")


def test_install_creates_local_rules_when_missing(tmp_path, capsys):
    home = tmp_path / "home"

    code, _ = run_json(capsys, ["install", "--no-link", "--json"], home)

    assert code == sm.EXIT_OK
    text = local_file(home).read_text(encoding="utf-8")
    assert BLOCK_BEGIN in text and BLOCK_END in text


def test_install_updates_block_without_duplicating(tmp_path, capsys):
    home = tmp_path / "home"
    first = home / "first-store"
    second = home / "second-store"
    run_json(capsys, ["install", "--path", str(first), "--no-link", "--json"], home)

    code, _ = run_json(capsys, ["install", "--path", str(second), "--no-link", "--json"], home)

    assert code == sm.EXIT_OK
    text = local_file(home).read_text(encoding="utf-8")
    assert text.count(BLOCK_BEGIN) == 1
    assert str(first) not in text
    assert str(second) in text


@pytest.mark.skipif(os.name == "nt", reason="需要软链")
def test_install_creates_visible_link(tmp_path, capsys):
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_OK
    link = home / "agent-memory"
    assert link.is_symlink()
    assert link.resolve() == store(home).resolve()
    assert report["link"]["action"] == "created"

    code, report = run_json(capsys, ["install", "--json"], home)
    assert report["link"]["action"] == "unchanged"


def test_install_without_link(tmp_path, capsys):
    home = tmp_path / "home"

    run_json(capsys, ["install", "--no-link", "--json"], home)

    assert not (home / "agent-memory").exists()
    assert not (home / "agent-memory").is_symlink()


def test_link_conflict_requires_force(tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    occupied = home / "agent-memory"
    occupied.write_text("用户自己的目录文件\n", encoding="utf-8")

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_CONFLICT
    assert report["ok"] is False
    assert occupied.read_text(encoding="utf-8") == "用户自己的目录文件\n"
    assert not store(home).exists()

    code, report = run_json(capsys, ["install", "--force", "--json"], home)

    assert code == sm.EXIT_OK
    assert (home / "agent-memory").is_symlink()
    backups = list(home.glob("agent-memory.bak.*"))
    assert len(backups) == 1


def test_link_failure_is_skipped_not_copied(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"

    def boom(*args, **kwargs):
        raise OSError("symlink not permitted")

    monkeypatch.setattr(sm.os, "symlink", boom)

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["link"]["status"] == "skipped"
    assert not (home / "agent-memory").exists()


def test_status_reports_missing_then_ok(tmp_path, capsys):
    home = tmp_path / "home"

    code, report = run_json(capsys, ["status", "--json"], home)

    assert code == sm.EXIT_ERROR
    assert report["ok"] is False
    assert all(item["status"] == "missing" for item in report["results"])

    run_json(capsys, ["install", "--no-link", "--json"], home)
    code, report = run_json(capsys, ["status", "--no-link", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["ok"] is True
    assert report["changed"] is False
    assert report["local"]["action"] == "unchanged"


def test_sync_restores_missing_files_only(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)
    root = store(home)
    (root / "README.md").unlink()
    (root / "MEMORY.md").write_text("用户手写\n", encoding="utf-8")

    code, report = run_json(capsys, ["sync", "--json"], home)

    assert code == sm.EXIT_OK
    assert (root / "README.md").is_file()
    assert (root / "MEMORY.md").read_text(encoding="utf-8") == "用户手写\n"
    assert report["changed"] is True


def test_uninstall_keeps_data_and_strips_block(tmp_path, capsys):
    home = tmp_path / "home"
    local = local_file(home)
    local.parent.mkdir(parents=True)
    original = "# 本机专属规则\n\n- 私有 skill: /opt/skills\n"
    local.write_text(original, encoding="utf-8")
    run_json(capsys, ["install", "--json"], home)

    code, report = run_json(capsys, ["uninstall", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["changed"] is True
    text = local.read_text(encoding="utf-8")
    assert BLOCK_BEGIN not in text and BLOCK_END not in text
    assert "私有 skill: /opt/skills" in text
    assert store(home).is_dir()
    assert (store(home) / "MEMORY.md").is_file()
    assert not (home / "agent-memory").is_symlink()


def test_uninstall_purge_requires_confirmation(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)

    code = sm.main(["uninstall", "--purge", "--json"], home=home)
    capsys.readouterr()
    assert code == sm.EXIT_ERROR
    assert store(home).is_dir()

    code, _ = run_json(capsys, ["uninstall", "--purge", "--yes", "--json"], home)
    assert code == sm.EXIT_OK
    assert not store(home).exists()


def test_human_output_reports_store_and_status(tmp_path, capsys):
    home = tmp_path / "home"

    code = sm.main(["install", "--no-link"], home=home)
    out = capsys.readouterr().out

    assert code == sm.EXIT_OK
    assert "store:" in out
    assert "ok: true" in out

    code = sm.main(["status", "--no-link"], home=home)
    out = capsys.readouterr().out
    assert "ok: true" in out


def test_install_appends_block_to_empty_local_file(tmp_path, capsys):
    home = tmp_path / "home"
    local = local_file(home)
    local.parent.mkdir(parents=True)
    local.write_text("", encoding="utf-8")

    code, _ = run_json(capsys, ["install", "--no-link", "--json"], home)

    assert code == sm.EXIT_OK
    text = local.read_text(encoding="utf-8")
    assert text.startswith(BLOCK_BEGIN)


def test_install_accepts_relative_link(tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    os.symlink(".philosophy/agent-memory", home / "agent-memory")

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["link"]["action"] == "unchanged"


def test_dry_run_link_conflict_is_reported_not_applied(tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()
    occupied = home / "agent-memory"
    occupied.write_text("占位\n", encoding="utf-8")

    code, report = run_json(capsys, ["install", "--force", "--dry-run", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["link"]["action"] == "would-replace"
    assert occupied.read_text(encoding="utf-8") == "占位\n"
    assert not store(home).exists()


def test_uninstall_leaves_foreign_link_and_blockless_local(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)
    local = local_file(home)
    local.write_text("# 本机专属规则\n\n- 只有我自己写的内容\n", encoding="utf-8")
    foreign = home / "agent-memory"
    foreign.write_text("用户自己的文件\n", encoding="utf-8")

    code, report = run_json(capsys, ["uninstall", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["link"]["action"] == "left"
    assert report["local"]["action"] == "left"
    assert foreign.is_file()
    assert "只有我自己写的内容" in local.read_text(encoding="utf-8")


def test_sync_keeps_custom_categories(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(
        capsys,
        ["install", "--no-link", "--categories", "甲", "乙", "--json"],
        home,
    )
    root = store(home)
    (root / "MEMORY.md").unlink()

    code, _ = run_json(capsys, ["sync", "--json"], home)

    assert code == sm.EXIT_OK
    text = (root / "MEMORY.md").read_text(encoding="utf-8")
    assert "甲" in text and "乙" in text
    assert "协作方式" not in text


def test_force_link_failure_leaves_original_in_place(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    occupied = home / "agent-memory"
    occupied.write_text("用户自己的文件\n", encoding="utf-8")

    def boom(*args, **kwargs):
        raise OSError("symlink not permitted")

    monkeypatch.setattr(sm.os, "symlink", boom)

    code, report = run_json(capsys, ["install", "--force", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["link"]["action"] == "skipped"
    assert occupied.read_text(encoding="utf-8") == "用户自己的文件\n"
    assert not list(home.glob("agent-memory.bak.*"))


def test_sync_falls_back_when_config_unreadable(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)
    root = store(home)
    (root / "config.json").write_text("{ 不是 JSON", encoding="utf-8")
    (root / "MEMORY.md").unlink()

    code, _ = run_json(capsys, ["sync", "--json"], home)

    assert code == sm.EXIT_OK
    assert "协作方式" in (root / "MEMORY.md").read_text(encoding="utf-8")


def test_sync_falls_back_when_categories_empty(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)
    root = store(home)
    (root / "config.json").write_text(
        json.dumps({"version": 1, "categories": []}), encoding="utf-8"
    )
    (root / "MEMORY.md").unlink()

    code, _ = run_json(capsys, ["sync", "--json"], home)

    assert code == sm.EXIT_OK
    assert "协作方式" in (root / "MEMORY.md").read_text(encoding="utf-8")


def test_human_output_marks_skipped_link(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"

    def boom(*args, **kwargs):
        raise OSError("symlink not permitted")

    monkeypatch.setattr(sm.os, "symlink", boom)

    code = sm.main(["install"], home=home)
    out = capsys.readouterr().out

    assert code == sm.EXIT_OK
    assert "已跳过" in out


def test_human_output_for_uninstall(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)

    code = sm.main(["uninstall", "--no-link"], home=home)
    out = capsys.readouterr().out

    assert code == sm.EXIT_OK
    assert "local:" in out


def test_windows_junction_fallback(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"

    def no_symlink(*args, **kwargs):
        raise OSError("symlink not permitted")

    def junction(store, link):
        Path(link).write_text("junction", encoding="utf-8")
        return True

    monkeypatch.setattr(sm.os, "symlink", no_symlink)
    monkeypatch.setattr(sm, "_is_windows", lambda: True)
    monkeypatch.setattr(sm, "_make_junction", junction)

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["link"]["action"] == "created"
    assert (home / "agent-memory").read_text(encoding="utf-8") == "junction"


def test_windows_junction_failure_is_skipped(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"

    def no_symlink(*args, **kwargs):
        raise OSError("symlink not permitted")

    monkeypatch.setattr(sm.os, "symlink", no_symlink)
    monkeypatch.setattr(sm, "_is_windows", lambda: True)
    monkeypatch.setattr(sm, "_make_junction", lambda store, link: False)

    code, report = run_json(capsys, ["install", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["link"]["action"] == "skipped"
    assert not (home / "agent-memory").exists()


def test_make_junction_calls_mklink(tmp_path, monkeypatch):
    calls = {}

    class Result:
        returncode = 0

    def fake_run(command, **kwargs):
        calls["command"] = command
        return Result()

    monkeypatch.setattr(sm.subprocess, "run", fake_run)

    assert sm._make_junction(tmp_path / "store", tmp_path / "link") is True
    assert calls["command"][:3] == ["cmd", "/c", "mklink"]
    assert calls["command"][3:5] == ["/J", str(tmp_path / "link")]


def test_make_junction_reports_failure(tmp_path, monkeypatch):
    class Result:
        returncode = 1

    monkeypatch.setattr(sm.subprocess, "run", lambda *a, **k: Result())
    assert sm._make_junction(tmp_path / "store", tmp_path / "link") is False

    def boom(*args, **kwargs):
        raise OSError("cmd missing")

    monkeypatch.setattr(sm.subprocess, "run", boom)
    assert sm._make_junction(tmp_path / "store", tmp_path / "link") is False


def test_status_resolves_store_from_local_rules(tmp_path, capsys):
    home = tmp_path / "home"
    custom = home / "custom-store"
    run_json(capsys, ["install", "--path", str(custom), "--no-link", "--json"], home)

    code, report = run_json(capsys, ["status", "--no-link", "--json"], home)

    assert code == sm.EXIT_OK
    assert report["store"] == str(custom)
    assert not (home / ".philosophy").exists()


def test_install_updates_categories_with_backup(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)
    config = store(home) / "config.json"

    code, report = run_json(
        capsys, ["install", "--no-link", "--categories", "甲", "乙", "--json"], home
    )

    assert code == sm.EXIT_OK
    assert report["changed"] is True
    payload = json.loads(config.read_text(encoding="utf-8"))
    assert payload["categories"] == ["甲", "乙"]
    assert list(config.parent.glob("config.json.bak.*"))


def test_install_categories_dry_run_changes_nothing(tmp_path, capsys):
    home = tmp_path / "home"
    run_json(capsys, ["install", "--no-link", "--json"], home)
    config = store(home) / "config.json"
    before = config.read_text(encoding="utf-8")

    code, report = run_json(
        capsys,
        ["install", "--no-link", "--categories", "甲", "--dry-run", "--json"],
        home,
    )

    assert code == sm.EXIT_OK
    assert report["changed"] is False
    assert config.read_text(encoding="utf-8") == before
    assert any(item["action"] == "would-update" for item in report["results"])
