from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pytest
import setup_agents as sa

SOURCE_TEXT = sa.MANAGED_MARKER + "\n\n# 测试全局规则\n\n## 0. 简洁\n"

LOCAL_TEMPLATE_TEXT = "# 本机专属规则\n\n<!--\n只写本机环境信息。\n-->\n"


def make_source(tmp_path: Path, text: str = SOURCE_TEXT) -> Path:
    source = tmp_path / "skill" / "AGENTS.md"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(text, encoding="utf-8")
    return source


def make_local_template(source: Path, text: str = LOCAL_TEMPLATE_TEXT) -> Path:
    template = source.parent / "LOCAL.md"
    template.write_text(text, encoding="utf-8")
    return template


def targets(home: Path) -> dict[str, Path]:
    return {target.name: target.path for target in sa.build_targets(home)}


def run_json(capsys, argv: list[str], home: Path, source: Path) -> tuple[int, dict]:
    code = sa.main(argv, home=home, source=source)
    captured = capsys.readouterr()
    return code, json.loads(captured.out)


posix_only = pytest.mark.skipif(os.name == "nt", reason="需要软链")


@posix_only
def test_install_creates_symlink_chain(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["ok"] is True
    assert report["changed"] is True
    paths = targets(home)
    for name in ("hub", "codex", "claude"):
        assert paths[name].is_symlink()
        assert paths[name].read_text(encoding="utf-8") == SOURCE_TEXT
    assert Path(os.readlink(paths["hub"])).resolve() == source.resolve()
    assert Path(os.readlink(paths["codex"])).resolve() == paths["hub"].resolve()
    assert Path(os.readlink(paths["claude"])).resolve() == paths["hub"].resolve()


def test_install_is_idempotent(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    assert sa.main(["install", "--json"], home=home, source=source) == sa.EXIT_OK
    capsys.readouterr()
    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is False
    assert all(item["action"] == "unchanged" for item in report["results"])


def test_install_conflict_backs_up_and_takes_over(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    claude.write_text("用户原文件\n第二行\n", encoding="utf-8")

    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["ok"] is True
    assert report["changed"] is True
    assert "测试全局规则" in claude.read_text(encoding="utf-8")
    claude_item = next(item for item in report["results"] if item["name"] == "claude")
    assert claude_item["status"] == sa.CONFLICT
    assert claude_item["action"] == "replaced"
    assert "字节" in claude_item["overview"] and "2 行" in claude_item["overview"]
    backups = list(claude.parent.glob("CLAUDE.md.bak.*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "用户原文件\n第二行\n"
    assert claude_item["backup"] == str(backups[0])


def test_install_copy_mode(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--copy", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert all(item["mode"] == "copy" for item in report["results"])
    for path in targets(home).values():
        assert not path.is_symlink()
        assert path.read_text(encoding="utf-8") == SOURCE_TEXT
    assert sa.main(["status"], home=home, source=source) == sa.EXIT_OK


def test_install_falls_back_to_copy(tmp_path, capsys, monkeypatch):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    def broken_symlink(*args, **kwargs):
        raise OSError("symlink 不可用")

    monkeypatch.setattr(sa.os, "symlink", broken_symlink)
    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert all(item["mode"] == "copy" for item in report["results"])
    for path in targets(home).values():
        assert not path.is_symlink()
        assert path.read_text(encoding="utf-8") == SOURCE_TEXT


@posix_only
def test_sync_repairs_broken_links(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK
    capsys.readouterr()

    targets(home)["hub"].unlink()
    code, report = run_json(capsys, ["sync", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is True
    assert targets(home)["hub"].is_symlink()
    assert targets(home)["codex"].is_symlink()
    assert targets(home)["claude"].is_symlink()


def test_sync_refreshes_stale_copy(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install", "--copy"], home=home, source=source) == sa.EXIT_OK

    source.write_text(SOURCE_TEXT + "\n新增规则\n", encoding="utf-8")
    capsys.readouterr()
    code, report = run_json(capsys, ["sync", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is True
    for path in targets(home).values():
        assert "新增规则" in path.read_text(encoding="utf-8")


def test_sync_conflict_backs_up_and_takes_over(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install", "--copy"], home=home, source=source) == sa.EXIT_OK

    claude = targets(home)["claude"]
    claude.write_text("用户改过", encoding="utf-8")
    capsys.readouterr()

    code, report = run_json(capsys, ["sync", "--json"], home, source)
    assert code == sa.EXIT_OK
    assert "测试全局规则" in claude.read_text(encoding="utf-8")
    claude_item = next(item for item in report["results"] if item["name"] == "claude")
    assert claude_item["status"] == sa.CONFLICT
    assert claude_item["action"] == "replaced"
    assert claude_item["backup"]
    backups = list(claude.parent.glob("CLAUDE.md.bak.*"))
    assert any(item.read_text(encoding="utf-8") == "用户改过" for item in backups)


def test_status_reports_missing(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["status", "--json"], home, source)

    assert code == sa.EXIT_ERROR
    assert report["ok"] is False
    assert all(item["status"] == "missing" for item in report["results"])


def test_status_reports_stale_copy(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install", "--copy"], home=home, source=source) == sa.EXIT_OK

    source.write_text(SOURCE_TEXT + "\n更新\n", encoding="utf-8")
    capsys.readouterr()
    code, report = run_json(capsys, ["status", "--json"], home, source)

    assert code == sa.EXIT_ERROR
    assert any(item["status"] == "stale" for item in report["results"])


def test_status_human_output(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install", "--copy"], home=home, source=source) == sa.EXIT_OK
    capsys.readouterr()

    code = sa.main(["status"], home=home, source=source)

    out = capsys.readouterr().out
    assert code == sa.EXIT_OK
    assert "ok: true" in out
    assert "changed: false" in out


def test_uninstall_removes_and_restores_backup(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    claude.write_text("旧配置", encoding="utf-8")
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK
    capsys.readouterr()

    code, report = run_json(capsys, ["uninstall", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is True
    assert claude.read_text(encoding="utf-8") == "旧配置"
    assert not (home / ".agents" / "AGENTS.md").exists()
    assert not (home / ".codex" / "AGENTS.md").exists()


def test_uninstall_leaves_foreign_file(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    claude.write_text("别人的文件", encoding="utf-8")

    code, report = run_json(capsys, ["uninstall", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is False
    assert claude.read_text(encoding="utf-8") == "别人的文件"
    assert report["results"][1]["action"] == "left"


def test_uninstall_dry_run_keeps_files(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK
    capsys.readouterr()

    code, report = run_json(capsys, ["uninstall", "--dry-run", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is False
    assert (home / ".agents" / "AGENTS.md").exists()


@posix_only
def test_uninstall_leaves_foreign_symlink(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    other = tmp_path / "other.md"
    other.write_text("x", encoding="utf-8")
    os.symlink(other, claude)

    code, report = run_json(capsys, ["uninstall", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert claude.is_symlink()
    claude_result = next(item for item in report["results"] if item["name"] == "claude")
    assert "未删除" in claude_result["detail"]


@posix_only
def test_foreign_symlink_is_backed_up_and_replaced(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    other = tmp_path / "elsewhere.md"
    other.write_text("x", encoding="utf-8")
    os.symlink(other, claude)

    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert any(
        item["name"] == "claude" and item["status"] == "conflict" for item in report["results"]
    )
    # 新链接仍指向 hub（与正常安装一致），但已不再指向外来文件
    assert Path(os.readlink(claude)).resolve() == targets(home)["hub"].resolve()
    backups = list(claude.parent.glob("CLAUDE.md.bak.*"))
    assert len(backups) == 1
    assert os.path.islink(backups[0])
    assert Path(os.readlink(backups[0])) == other


def test_directory_at_target_is_blocked(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.mkdir(parents=True)

    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_ERROR
    assert any(
        item["name"] == "claude"
        and item["status"] == sa.BLOCKED
        and item["detail"].startswith("已存在的路径")
        for item in report["results"]
    )


def test_dry_run_makes_no_changes(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--dry-run", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["dry_run"] is True
    assert report["changed"] is False
    assert not (home / ".agents" / "AGENTS.md").exists()


def test_missing_source_returns_error(tmp_path, capsys):
    home = tmp_path / "home"
    source = tmp_path / "nope.md"

    assert sa.main(["install"], home=home, source=source) == sa.EXIT_ERROR
    assert "源文件不存在" in capsys.readouterr().err

    assert sa.main(["status"], home=home, source=source) == sa.EXIT_ERROR
    assert "源文件不存在" in capsys.readouterr().err


def test_backup_path_avoids_collision(tmp_path):
    path = tmp_path / "AGENTS.md"
    path.write_text("x", encoding="utf-8")
    now = datetime(2026, 11, 26, 21, 0, 0)

    first = sa.backup_path(path, now)
    first.write_text("1", encoding="utf-8")
    second = sa.backup_path(path, now)

    assert first != second
    assert second.name.endswith("-2")


def test_human_output_mentions_takeover(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    claude.write_text("x", encoding="utf-8")

    code = sa.main(["install"], home=home, source=source)

    out = capsys.readouterr().out
    assert code == sa.EXIT_OK
    assert "[replaced]" in out
    assert "原文件:" in out
    assert "已备份接管" in out
    assert ".bak." in out


def test_inspect_reports_ok_for_copy_and_symlink(tmp_path):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK

    states = [sa.inspect(target, source, home) for target in sa.build_targets(home)]

    assert all(state.status == sa.OK for state in states)


def test_build_targets_order(tmp_path, monkeypatch):
    monkeypatch.delenv("PI_CODING_AGENT_DIR", raising=False)
    names = [target.name for target in sa.build_targets(tmp_path)]
    assert names == ["hub", "codex", "claude", "agy", "grok", "pi", "opencode"]


def test_build_targets_pi_dir_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("PI_CODING_AGENT_DIR", "custom-pi")
    paths = targets(tmp_path)
    assert paths["pi"] == tmp_path / "custom-pi" / "AGENTS.md"


def test_build_targets_pi_dir_env_absolute_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("PI_CODING_AGENT_DIR", "/Users/someone/.pi/agent")
    paths = targets(tmp_path)
    assert paths["pi"] == tmp_path / ".pi" / "agent" / "AGENTS.md"


def test_is_absolute_path_cross_platform():
    assert sa._is_absolute_path("/Users/x") is True
    assert sa._is_absolute_path("//server/share") is True  # UNC 在两个平台都是绝对
    assert sa._is_absolute_path("relative/dir") is False
    if os.name == "nt":
        assert sa._is_absolute_path("C:\\Users\\x") is True


def test_build_targets_pi_dir_env_relative(tmp_path, monkeypatch):
    monkeypatch.setenv("PI_CODING_AGENT_DIR", "rel-pi")
    paths = targets(tmp_path)
    assert paths["pi"] == tmp_path / "rel-pi" / "AGENTS.md"


def test_build_targets_pi_dir_default(tmp_path, monkeypatch):
    monkeypatch.delenv("PI_CODING_AGENT_DIR", raising=False)
    paths = targets(tmp_path)
    assert paths["pi"] == tmp_path / ".pi" / "agent" / "AGENTS.md"


@posix_only
def test_install_links_all_agent_targets(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code, _report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    paths = targets(home)
    assert paths["agy"] == home / ".gemini" / "config" / "AGENTS.md"
    assert paths["grok"] == home / ".grok" / "AGENTS.md"
    assert paths["opencode"] == home / ".config" / "opencode" / "AGENTS.md"
    for name in ("agy", "grok", "pi", "opencode"):
        assert paths[name].is_symlink(), name
        assert Path(os.readlink(paths[name])).resolve() == paths["hub"].resolve(), name
        assert paths[name].read_text(encoding="utf-8") == SOURCE_TEXT, name


@posix_only
def test_inspect_accepts_relative_symlink(tmp_path):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK

    claude = targets(home)["claude"]
    claude.unlink()
    os.symlink("../.agents/AGENTS.md", claude)

    state = sa.inspect(sa.build_targets(home)[2], source, home)

    assert state.status == sa.OK


@posix_only
def test_uninstall_removes_relative_symlink(tmp_path):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK

    claude = targets(home)["claude"]
    claude.unlink()
    os.symlink("../.agents/AGENTS.md", claude)

    assert sa.main(["uninstall"], home=home, source=source) == sa.EXIT_OK
    assert not claude.is_symlink()


def test_dry_run_with_conflict_makes_no_changes(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    claude = home / ".claude" / "CLAUDE.md"
    claude.parent.mkdir(parents=True)
    claude.write_text("x", encoding="utf-8")

    code, report = run_json(capsys, ["install", "--dry-run", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is False
    claude_item = next(item for item in report["results"] if item["name"] == "claude")
    assert claude_item["status"] == sa.CONFLICT
    assert claude_item["backup"] is None
    assert "字节" in claude_item["overview"]
    assert claude.read_text(encoding="utf-8") == "x"
    assert not list(claude.parent.glob("CLAUDE.md.bak.*"))


def test_human_output_dry_run(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code = sa.main(["install", "--dry-run"], home=home, source=source)

    out = capsys.readouterr().out
    assert code == sa.EXIT_OK
    assert "dry-run" in out


def test_is_managed_rejects_directory(tmp_path):
    directory = tmp_path / "dir"
    directory.mkdir()
    assert sa._is_managed(directory) is False


@posix_only
def test_is_managed_rejects_symlink(tmp_path):
    link = tmp_path / "link"
    os.symlink(tmp_path / "missing", link)
    assert sa._is_managed(link) is False


def test_is_managed_returns_false_on_read_error(tmp_path, monkeypatch):
    path = tmp_path / "AGENTS.md"
    path.write_text("x", encoding="utf-8")

    def boom(*args, **kwargs):
        raise OSError("read failed")

    monkeypatch.setattr(Path, "read_text", boom)
    assert sa._is_managed(path) is False


def test_read_text_raises_setup_error(tmp_path):
    directory = tmp_path / "dir"
    directory.mkdir()
    with pytest.raises(sa.SetupError):
        sa._read_text(directory)


def test_same_path_falls_back_when_resolve_fails():
    class BrokenPath:
        def resolve(self):
            raise OSError("boom")

        def absolute(self):
            return Path("/tmp/fallback")

    assert sa._same_path(BrokenPath(), BrokenPath()) is True


def test_same_path_strips_windows_extended_prefix(tmp_path):
    plain = tmp_path / ".agents" / "AGENTS.md"
    extended = Path("\\\\?\\" + str(plain))

    assert sa._same_path(plain, extended) is True
    assert sa._same_path(extended, plain) is True
    assert sa._same_path(plain, tmp_path / ".agents" / "OTHER.md") is False


def test_same_path_is_case_insensitive_on_windows_only(tmp_path):
    upper = tmp_path / "AGENTS.MD"
    lower = tmp_path / "agents.md"

    if os.name == "nt":
        assert sa._same_path(upper, lower) is True
    else:
        assert sa._same_path(upper, lower) is False


@posix_only
def test_inspect_accepts_device_prefix_link(tmp_path, monkeypatch):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK

    hub = targets(home)["hub"]
    real = Path(os.readlink(hub))
    monkeypatch.setattr(sa.os, "readlink", lambda path: "\\\\?\\" + str(real))

    state = sa.inspect(sa.build_targets(home)[0], source, home)

    assert state.status == sa.OK


def test_remove_raises_setup_error(tmp_path):
    directory = tmp_path / "dir"
    directory.mkdir()
    with pytest.raises(sa.SetupError):
        sa._remove(directory)


def test_make_backup_raises_setup_error(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(sa.SetupError):
        sa.make_backup(blocker / "AGENTS.md")


def test_inspect_readlink_failure(tmp_path, monkeypatch):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK

    def boom(path):
        raise OSError("readlink failed")

    monkeypatch.setattr(sa.os, "readlink", boom)
    state = sa.inspect(sa.build_targets(home)[0], source, home)

    assert state.status == sa.BROKEN
    assert "无法读取链接" in state.detail


def test_install_copy_failure_returns_error(tmp_path, capsys, monkeypatch):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    def boom(*args, **kwargs):
        raise OSError("copy failed")

    monkeypatch.setattr(sa.shutil, "copy2", boom)
    code = sa.main(["install", "--copy"], home=home, source=source)

    assert code == sa.EXIT_ERROR
    assert "写入" in capsys.readouterr().err


def test_install_parent_failure_returns_error(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    (home / ".agents").write_text("not a dir", encoding="utf-8")

    code = sa.main(["install"], home=home, source=source)

    assert code == sa.EXIT_ERROR
    assert "父目录" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# 本机专属规则 LOCAL.md
# ---------------------------------------------------------------------------


def test_install_creates_local_from_template(tmp_path, capsys):
    source = make_source(tmp_path)
    make_local_template(source)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is True
    local = report["local"]
    assert local["action"] == sa.LOCAL_CREATED
    assert local["status"] == sa.LOCAL_EMPTY
    target = home / ".agents" / "LOCAL.md"
    assert local["path"] == str(target)
    assert target.read_text(encoding="utf-8") == LOCAL_TEMPLATE_TEXT


def test_install_never_overwrites_existing_local(tmp_path, capsys):
    source = make_source(tmp_path)
    make_local_template(source)
    home = tmp_path / "home"
    target = home / ".agents" / "LOCAL.md"
    target.parent.mkdir(parents=True)
    target.write_text("# 我的本机规则\n\n私有 skill 包在 ~/dev/skills/\n", encoding="utf-8")

    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["local"]["action"] == sa.LOCAL_KEPT
    assert report["local"]["status"] == sa.LOCAL_FILLED
    assert "私有 skill 包" in target.read_text(encoding="utf-8")


def test_install_skips_local_when_template_missing(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["local"]["action"] == sa.LOCAL_NO_TEMPLATE
    assert not (home / ".agents" / "LOCAL.md").exists()


def test_install_dry_run_does_not_create_local(tmp_path, capsys):
    source = make_source(tmp_path)
    make_local_template(source)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["install", "--dry-run", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["changed"] is False
    assert report["local"]["action"] == sa.LOCAL_WOULD_CREATE
    assert not (home / ".agents" / "LOCAL.md").exists()


def test_sync_creates_local_when_missing(tmp_path, capsys):
    source = make_source(tmp_path)
    make_local_template(source)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK
    capsys.readouterr()
    (home / ".agents" / "LOCAL.md").unlink()

    code, report = run_json(capsys, ["sync", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["local"]["action"] == sa.LOCAL_CREATED
    assert (home / ".agents" / "LOCAL.md").exists()


def test_status_reports_local_missing(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"

    code, report = run_json(capsys, ["status", "--json"], home, source)

    assert code == sa.EXIT_ERROR
    assert report["local"]["status"] == sa.LOCAL_MISSING
    assert report["local"]["action"] == sa.LOCAL_NONE


def test_status_reports_local_filled(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    target = home / ".agents" / "LOCAL.md"
    target.parent.mkdir(parents=True)
    target.write_text("# 本机专属规则\n\n## 私有 skill 包\n\n见 ~/dev/skills/\n", encoding="utf-8")

    code, report = run_json(capsys, ["status", "--json"], home, source)

    assert code == sa.EXIT_ERROR
    assert report["local"]["status"] == sa.LOCAL_FILLED


def test_status_does_not_create_local(tmp_path, capsys):
    source = make_source(tmp_path)
    make_local_template(source)
    home = tmp_path / "home"

    sa.main(["status"], home=home, source=source)
    capsys.readouterr()

    assert not (home / ".agents" / "LOCAL.md").exists()


def test_uninstall_keeps_local(tmp_path, capsys):
    source = make_source(tmp_path)
    home = tmp_path / "home"
    assert sa.main(["install"], home=home, source=source) == sa.EXIT_OK
    capsys.readouterr()
    target = home / ".agents" / "LOCAL.md"
    target.write_text("# 我的本机规则\n", encoding="utf-8")

    code, report = run_json(capsys, ["uninstall", "--json"], home, source)

    assert code == sa.EXIT_OK
    assert report["local"]["action"] == sa.LOCAL_KEPT
    assert "未删除" in report["local"]["detail"]
    assert target.exists()


def test_local_status_treats_comment_only_as_empty(tmp_path):
    path = tmp_path / "LOCAL.md"
    path.write_text("# 标题\n\n<!--\n只有注释\n-->\n", encoding="utf-8")

    assert sa.local_status(path) == sa.LOCAL_EMPTY


def test_local_status_treats_blank_file_as_empty(tmp_path):
    path = tmp_path / "LOCAL.md"
    path.write_text("<!--\n只有注释\n-->\n\n\n", encoding="utf-8")

    assert sa.local_status(path) == sa.LOCAL_EMPTY


def test_local_status_treats_heading_only_as_empty(tmp_path):
    path = tmp_path / "LOCAL.md"
    path.write_text("# 标题\n\n## 二级标题\n", encoding="utf-8")

    assert sa.local_status(path) == sa.LOCAL_EMPTY


def test_local_status_read_error_is_missing(tmp_path, monkeypatch):
    path = tmp_path / "LOCAL.md"
    path.write_text("x", encoding="utf-8")

    def boom(*args, **kwargs):
        raise OSError("read failed")

    monkeypatch.setattr(Path, "read_text", boom)
    assert sa.local_status(path) == sa.LOCAL_MISSING


def test_ensure_local_reports_write_error(tmp_path, monkeypatch):
    target = tmp_path / "home" / ".agents" / "LOCAL.md"
    template = tmp_path / "skill" / "LOCAL.md"
    template.parent.mkdir(parents=True)
    template.write_text(LOCAL_TEMPLATE_TEXT, encoding="utf-8")

    def boom(*args, **kwargs):
        raise OSError("copy failed")

    monkeypatch.setattr(sa.shutil, "copy2", boom)
    with pytest.raises(sa.SetupError):
        sa.ensure_local(target, template, dry_run=False)


def test_local_template_follows_source_directory(tmp_path):
    source = make_source(tmp_path)

    assert sa.local_template(source) == tmp_path / "skill" / "LOCAL.md"
    assert sa.local_target(tmp_path / "home") == tmp_path / "home" / ".agents" / "LOCAL.md"


def test_human_output_shows_local(tmp_path, capsys):
    source = make_source(tmp_path)
    make_local_template(source)
    home = tmp_path / "home"

    sa.main(["install"], home=home, source=source)

    out = capsys.readouterr().out
    assert "local:" in out
    assert "已创建空骨架" in out
