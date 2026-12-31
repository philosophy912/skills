#!/usr/bin/env python3
"""安装与同步全局 AGENTS.md 到各 AI agent 的配置目录。"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

MANAGED_MARKER = "<!-- 由 setup-philosophy-agents 管理"
DEFAULT_SOURCE = Path(__file__).resolve().parent.parent / "AGENTS.md"

LOCAL_FILENAME = "LOCAL.md"

LOCAL_MISSING = "missing"
LOCAL_EMPTY = "empty"
LOCAL_FILLED = "filled"

LOCAL_CREATED = "created"
LOCAL_KEPT = "kept"
LOCAL_NO_TEMPLATE = "no-template"
LOCAL_WOULD_CREATE = "would-create"
LOCAL_NONE = "none"

OK = "ok"
MISSING = "missing"
STALE = "stale"
BROKEN = "broken"
CONFLICT = "conflict"
BLOCKED = "blocked"  # 目录占位，无法备份接管

EXIT_OK = 0
EXIT_ERROR = 1


class SetupError(RuntimeError):
    """无法继续的错误。"""


@dataclass(frozen=True)
class Target:
    """一个需要安装的目标路径。"""

    name: str
    path: Path
    link_source: str  # source | hub


@dataclass
class State:
    """目标路径的当前状态。"""

    target: Target
    status: str
    detail: str = ""


@dataclass
class Change:
    """一次命令对某个目标产生的结果。"""

    target: Target
    status: str
    action: str
    mode: str = ""
    backup: Path | None = None
    detail: str = ""
    overview: str = ""


def _is_absolute_path(text: str) -> bool:
    """跨平台绝对路径判定：Windows 下 /开头 的 POSIX 形式也是绝对路径。"""
    return Path(text).is_absolute() or (text.startswith("/") and not text.startswith("//"))


def _pi_agent_dir(home: Path) -> Path:
    """Pi 的 agent 目录：优先 PI_CODING_AGENT_DIR，回退 ~/.pi/agent。

    环境变量只在「相对路径」时拼到传入 home 下；绝对路径视为环境逃逸
    （测试或异常环境下会指向真实 home），回退默认值。这样无论真实环境
    里有没有设该变量，传了自定义 home 的调用都不会碰到真实目录。
    绝对路径判定跨平台：Windows 上 /开头 的 POSIX 形式路径不带盘符，
    Path.is_absolute() 会误判为相对，这里一并识别。
    """
    override = os.environ.get("PI_CODING_AGENT_DIR", "").strip()
    if override and not _is_absolute_path(override):
        return home / Path(override).expanduser()
    return home / ".pi" / "agent"


def build_targets(home: Path) -> list[Target]:
    """返回全部安装目标；hub 必须排在前面。"""
    hub = home / ".agents" / "AGENTS.md"
    return [
        Target("hub", hub, "source"),
        Target("codex", home / ".codex" / "AGENTS.md", "hub"),
        Target("claude", home / ".claude" / "CLAUDE.md", "hub"),
        Target("agy", home / ".gemini" / "config" / "AGENTS.md", "hub"),
        Target("grok", home / ".grok" / "AGENTS.md", "hub"),
        Target("pi", _pi_agent_dir(home) / "AGENTS.md", "hub"),
        Target("opencode", home / ".config" / "opencode" / "AGENTS.md", "hub"),
    ]


def local_target(home: Path) -> Path:
    """本机专属规则的落点：与 hub 同目录，在 npx skills 的管辖范围之外。"""
    return home / ".agents" / LOCAL_FILENAME


def local_template(source: Path) -> Path:
    """本机专属规则的空骨架模板：与源 AGENTS.md 同目录。"""
    return source.parent / LOCAL_FILENAME


def _strip_comments(text: str) -> str:
    """去掉 HTML 注释。"""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def local_status(path: Path) -> str:
    """判断 LOCAL.md 状态：不存在 / 已创建未填写 / 已填写。"""
    if not path.exists() or not path.is_file():
        return LOCAL_MISSING
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return LOCAL_MISSING
    body = [line.strip() for line in _strip_comments(text).splitlines() if line.strip()]
    if not body:
        return LOCAL_EMPTY
    if all(line.startswith("#") for line in body):
        return LOCAL_EMPTY
    return LOCAL_FILLED


def ensure_local(target: Path, template: Path, *, dry_run: bool) -> tuple[str, str]:
    """确保 LOCAL.md 存在；已存在的一律不覆盖。返回 (动作, 状态)。"""
    if target.exists() or target.is_symlink():
        return LOCAL_KEPT, local_status(target)
    if not template.is_file():
        return LOCAL_NO_TEMPLATE, LOCAL_MISSING
    if dry_run:
        return LOCAL_WOULD_CREATE, LOCAL_MISSING
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template, target)
    except OSError as exc:
        raise SetupError(f"创建 {target} 失败: {exc}") from exc
    return LOCAL_CREATED, local_status(target)


def expected_for(target: Target, source: Path, home: Path) -> Path:
    """目标应该指向/复制自哪个文件。"""
    if target.link_source == "source":
        return source
    return home / ".agents" / "AGENTS.md"


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SetupError(f"无法读取 {path}: {exc}") from exc


def _strip_device_prefix(path: Path | str) -> str:
    """去掉 Windows 的 \\\\?\\ 扩展长度前缀；POSIX 路径原样返回。"""
    text = str(path)
    return text[4:] if text.startswith("\\\\?\\") else text


def _canonical_path(path: Path | str) -> str:
    """比对用的路径形态：去掉 \\\\?\\ 前缀、统一分隔符，Windows 上还忽略大小写。"""
    return os.path.normcase(os.path.normpath(_strip_device_prefix(path)))


def _resolve_for_compare(path: Path) -> Path:
    """resolve 前剥掉 \\\\?\\ 前缀：POSIX 上带前缀会被当成相对路径。"""
    target = Path(_strip_device_prefix(path)) if str(path).startswith("\\\\?\\") else path
    try:
        return target.resolve()
    except OSError:
        return target.absolute()


def _same_path(left: Path, right: Path) -> bool:
    return _canonical_path(_resolve_for_compare(left)) == _canonical_path(
        _resolve_for_compare(right)
    )


def _is_managed(path: Path) -> bool:
    """判断普通文件是否由本工具写入（带标记）。"""
    if path.is_symlink() or not path.is_file():
        return False
    try:
        return MANAGED_MARKER in path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def inspect(target: Target, source: Path, home: Path) -> State:
    """只读检查一个目标的当前状态。"""
    path = target.path
    expected = expected_for(target, source, home)

    if path.is_symlink():
        try:
            raw = os.readlink(path)
        except OSError as exc:
            return State(target, BROKEN, f"无法读取链接: {exc}")
        actual = Path(_strip_device_prefix(raw))
        if not actual.is_absolute():
            actual = path.parent / actual
        if not _same_path(actual, expected):
            return State(target, CONFLICT, f"链接指向 {actual}，期望 {expected}")
        if not expected.exists():
            return State(target, BROKEN, f"链接目标不存在: {expected}")
        return State(target, OK, f"-> {expected}")

    if not path.exists():
        return State(target, MISSING, "不存在")
    if not path.is_file():
        return State(target, BLOCKED, "已存在的路径是目录，需手动移开")
    if not _is_managed(path):
        return State(target, CONFLICT, "已存在且不是本工具管理的文件，将备份后接管")
    if _read_text(path) == _read_text(source):
        return State(target, OK, "复制内容已是最新")
    return State(target, STALE, "复制内容落后于源文件")


def backup_path(path: Path, now: datetime | None = None) -> Path:
    """生成一个不冲突的备份路径。"""
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.name}.bak.{stamp}")
    index = 1
    while candidate.exists() or candidate.is_symlink():
        index += 1
        candidate = path.with_name(f"{path.name}.bak.{stamp}-{index}")
    return candidate


def make_backup(path: Path) -> Path:
    """把现有文件/链接改名留档，返回备份路径。"""
    backup = backup_path(path)
    try:
        backup.parent.mkdir(parents=True, exist_ok=True)
        path.rename(backup)
    except OSError as exc:
        raise SetupError(f"备份 {path} 失败: {exc}") from exc
    return backup


def takeover_overview(path: Path) -> str:
    """被接管原文件的概况（大小/行数），只用于输出展示，不回显内容。"""
    if path.is_symlink():
        try:
            return f"符号链接 -> {os.readlink(path)}"
        except OSError:
            return "符号链接"
    try:
        size = path.stat().st_size
    except OSError:
        return "无法读取概况"
    try:
        lines = len(path.read_text(encoding="utf-8", errors="ignore").splitlines())
    except OSError:
        lines = 0
    return f"{size} 字节 / {lines} 行"


def _remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError as exc:
        raise SetupError(f"删除 {path} 失败: {exc}") from exc


def _write_target(
    path: Path,
    expected: Path,
    *,
    copy_only: bool,
    dry_run: bool,
) -> str:
    """写入链接或副本，返回实际使用的模式。"""
    if dry_run:
        return "copy" if copy_only else "symlink"

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() or path.is_symlink():
            _remove(path)

        if not copy_only:
            tmp = path.with_name(path.name + ".setup-tmp")
            tmp.unlink(missing_ok=True)
            try:
                os.symlink(expected, tmp)
                os.replace(tmp, path)
                return "symlink"
            except OSError:
                tmp.unlink(missing_ok=True)

        tmp = path.with_name(path.name + ".setup-tmp")
        tmp.unlink(missing_ok=True)
        try:
            shutil.copy2(expected, tmp)
            os.replace(tmp, path)
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            raise SetupError(f"写入 {path} 失败: {exc}") from exc
        return "copy"
    except OSError as exc:
        raise SetupError(f"创建 {path} 的父目录失败: {exc}") from exc


def _action_for(status: str) -> str:
    return {
        MISSING: "created",
        STALE: "refreshed",
        BROKEN: "repaired",
        CONFLICT: "replaced",
        BLOCKED: "blocked",
    }[status]


def _apply(
    state: State,
    source: Path,
    home: Path,
    *,
    copy_only: bool,
    dry_run: bool,
) -> Change:
    target = state.target
    expected = expected_for(target, source, home)
    backup = None
    overview = ""
    if state.status == CONFLICT:
        overview = takeover_overview(target.path)
        if not dry_run:
            backup = make_backup(target.path)

    mode = _write_target(
        target.path,
        expected,
        copy_only=copy_only,
        dry_run=dry_run,
    )
    return Change(
        target,
        state.status,
        _action_for(state.status),
        mode=mode,
        backup=backup,
        detail=state.detail,
        overview=overview,
    )


@dataclass
class LocalState:
    """本机专属规则 LOCAL.md 的状态与动作。"""

    path: Path
    status: str
    action: str
    detail: str = ""


def _build_report(
    command: str,
    source: Path,
    home: Path,
    changes: list[Change],
    *,
    ok: bool,
    exit_code: int,
    changed: bool,
    dry_run: bool,
    local: LocalState,
) -> dict:
    return {
        "command": command,
        "source": str(source),
        "home": str(home),
        "dry_run": dry_run,
        "ok": ok,
        "changed": changed,
        "exit_code": exit_code,
        "results": [
            {
                "name": change.target.name,
                "path": str(change.target.path),
                "status": change.status,
                "action": change.action,
                "mode": change.mode,
                "backup": str(change.backup) if change.backup else None,
                "detail": change.detail,
                "overview": change.overview,
            }
            for change in changes
        ],
        "local": {
            "path": str(local.path),
            "status": local.status,
            "action": local.action,
            "detail": local.detail,
        },
    }


def _print_human(report: dict) -> None:
    print(f"home: {report['home']}")
    print(f"source: {report['source']}")
    if report["dry_run"]:
        print("dry-run: 未做任何修改")
    for item in report["results"]:
        line = f"[{item['action']}] {item['name']}: {item['path']}"
        if item["mode"]:
            line += f" ({item['mode']})"
        if item["detail"]:
            line += f" — {item['detail']}"
        print(line)
        if item["status"] == CONFLICT:
            if item["overview"]:
                future = "将备份接管" if report["dry_run"] else "已备份接管"
                print(f"  原文件: {item['overview']}（{future}）")
            if item["backup"]:
                print(f"  备份: {item['backup']}")
        elif item["backup"]:
            print(f"  备份: {item['backup']}")
    local = report["local"]
    line = f"[{local['action']}] local: {local['path']}"
    if local["detail"]:
        line += f" — {local['detail']}"
    print(line)
    print(f"ok: {str(report['ok']).lower()}  changed: {str(report['changed']).lower()}")


def _local_detail(status: str) -> str:
    return {
        LOCAL_MISSING: "不存在",
        LOCAL_EMPTY: "已创建未填写",
        LOCAL_FILLED: "已填写",
    }[status]


_LOCAL_ACTION_DETAIL = {
    LOCAL_CREATED: "已创建空骨架，待填写",
    LOCAL_KEPT: "已存在，未改动",
    LOCAL_NO_TEMPLATE: "模板缺失，跳过",
    LOCAL_WOULD_CREATE: "将创建空骨架",
}


def _local_for_install(source: Path, home: Path, *, dry_run: bool) -> LocalState:
    """install/sync 用：缺失时用模板创建，已存在则一律不覆盖。"""
    target = local_target(home)
    template = local_template(source)
    action, status = ensure_local(target, template, dry_run=dry_run)
    detail = _LOCAL_ACTION_DETAIL.get(action, "")
    if action == LOCAL_NO_TEMPLATE:
        detail = f"{detail}：{template}"
    return LocalState(target, status, action, detail)


def _local_for_status(home: Path) -> LocalState:
    """status 用：只读报告，不做任何修改。"""
    target = local_target(home)
    status = local_status(target)
    return LocalState(target, status, LOCAL_NONE, _local_detail(status))


def _local_for_uninstall(home: Path) -> LocalState:
    """uninstall 用：用户内容不删除，只提示位置。"""
    target = local_target(home)
    status = local_status(target)
    return LocalState(target, status, LOCAL_KEPT, f"未删除（用户内容）：{_local_detail(status)}")


def _check_source(source: Path) -> None:
    if not source.is_file():
        raise SetupError(f"源文件不存在: {source}")


def _run_install_like(
    command: str,
    source: Path,
    home: Path,
    *,
    copy_only: bool,
    dry_run: bool,
) -> dict:
    _check_source(source)
    states = [inspect(target, source, home) for target in build_targets(home)]

    changes = []
    ok = True
    for state in states:
        if state.status == BLOCKED:
            ok = False
            changes.append(Change(state.target, state.status, "blocked", detail=state.detail))
        elif state.status == OK:
            changes.append(Change(state.target, OK, "unchanged"))
        else:
            changes.append(
                _apply(
                    state,
                    source,
                    home,
                    copy_only=copy_only,
                    dry_run=dry_run,
                )
            )

    local = _local_for_install(source, home, dry_run=dry_run)
    changed = not dry_run and (
        any(change.action in ("created", "replaced", "refreshed", "repaired") for change in changes)
        or local.action == LOCAL_CREATED
    )
    return _build_report(
        command,
        source,
        home,
        changes,
        ok=ok,
        exit_code=EXIT_OK if ok else EXIT_ERROR,
        changed=changed,
        dry_run=dry_run,
        local=local,
    )


def run_install(
    source: Path,
    home: Path,
    *,
    copy_only: bool = False,
    dry_run: bool = False,
) -> dict:
    return _run_install_like(
        "install",
        source,
        home,
        copy_only=copy_only,
        dry_run=dry_run,
    )


def run_sync(
    source: Path,
    home: Path,
    *,
    copy_only: bool = False,
    dry_run: bool = False,
) -> dict:
    return _run_install_like(
        "sync",
        source,
        home,
        copy_only=copy_only,
        dry_run=dry_run,
    )


def run_status(source: Path, home: Path) -> dict:
    _check_source(source)
    states = [inspect(target, source, home) for target in build_targets(home)]
    ok = all(state.status == OK for state in states)
    changes = [
        Change(state.target, state.status, state.status, detail=state.detail) for state in states
    ]
    return _build_report(
        "status",
        source,
        home,
        changes,
        ok=ok,
        exit_code=EXIT_OK if ok else EXIT_ERROR,
        changed=False,
        dry_run=False,
        local=_local_for_status(home),
    )


def _restore_latest_backup(path: Path, *, dry_run: bool) -> Path | None:
    if not path.parent.exists():
        return None
    candidates = sorted(
        path.parent.glob(path.name + ".bak.*"),
        key=lambda item: item.lstat().st_mtime,
        reverse=True,
    )
    if not candidates:
        return None
    latest = candidates[0]
    if not dry_run:
        try:
            os.replace(latest, path)
        except OSError as exc:
            raise SetupError(f"恢复备份 {latest} 失败: {exc}") from exc
    return latest


def run_uninstall(home: Path, source: Path, *, dry_run: bool = False) -> dict:
    changes = []
    for target in reversed(build_targets(home)):
        path = target.path
        expected = expected_for(target, source, home)
        action = "left"
        detail = ""

        if path.is_symlink():
            try:
                raw = os.readlink(path)
            except OSError as exc:
                detail = f"无法读取链接: {exc}"
            else:
                actual = Path(_strip_device_prefix(raw))
                if not actual.is_absolute():
                    actual = path.parent / actual
                if _same_path(actual, expected):
                    if not dry_run:
                        _remove(path)
                    action = "removed"
                else:
                    detail = f"链接指向 {actual}，未删除"
        elif path.is_file() and _is_managed(path):
            if not dry_run:
                _remove(path)
            action = "removed"
        elif path.exists():
            detail = "不是本工具管理的文件，未删除"

        backup = None
        if action == "removed":
            backup = _restore_latest_backup(path, dry_run=dry_run)
        changes.append(Change(target, action, action, backup=backup, detail=detail))

    changed = not dry_run and any(change.action == "removed" for change in changes)
    return _build_report(
        "uninstall",
        source,
        home,
        changes,
        ok=True,
        exit_code=EXIT_OK,
        changed=changed,
        dry_run=dry_run,
        local=_local_for_uninstall(home),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="setup_agents.py",
        description="安装并同步全局 AGENTS.md 到各 AI agent 的配置目录。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name in ("install", "sync"):
        sub = subparsers.add_parser(name)
        sub.add_argument(
            "--force",
            action="store_true",
            help="已废弃：冲突现在总是自动备份接管，保留仅为兼容旧脚本",
        )
        sub.add_argument("--dry-run", action="store_true", help="只预览，不修改")
        sub.add_argument("--copy", action="store_true", help="强制复制模式")
        sub.add_argument("--json", action="store_true", help="输出 JSON")

    status = subparsers.add_parser("status")
    status.add_argument("--json", action="store_true", help="输出 JSON")

    uninstall = subparsers.add_parser("uninstall")
    uninstall.add_argument("--dry-run", action="store_true", help="只预览，不修改")
    uninstall.add_argument("--json", action="store_true", help="输出 JSON")

    return parser


def main(
    argv: list[str] | None = None,
    *,
    home: Path | None = None,
    source: Path | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    home_path = Path(home) if home is not None else Path.home()
    source_path = Path(source) if source is not None else DEFAULT_SOURCE

    try:
        if args.command == "status":
            report = run_status(source_path, home_path)
        elif args.command == "install":
            report = run_install(
                source_path,
                home_path,
                copy_only=args.copy,
                dry_run=args.dry_run,
            )
        elif args.command == "sync":
            report = run_sync(
                source_path,
                home_path,
                copy_only=args.copy,
                dry_run=args.dry_run,
            )
        else:
            report = run_uninstall(home_path, source_path, dry_run=args.dry_run)
    except SetupError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human(report)
    return report["exit_code"]


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
