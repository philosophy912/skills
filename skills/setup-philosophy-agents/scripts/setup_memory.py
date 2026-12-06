#!/usr/bin/env python3
"""初始化与维护跨 agent 的全局记忆库。"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

DEFAULT_CATEGORIES = [
    "用户画像",
    "协作方式",
    "工具与环境",
    "领域知识",
    "决策记录",
    "其他",
]

CATEGORY_HINTS = {
    "用户画像": "角色、专长、语言与表达偏好",
    "协作方式": "怎么配合：边界、确认习惯、要避免的做法",
    "工具与环境": "本机工具、命令、路径、平台差异",
    "领域知识": "行业/业务里稳定成立的结论",
    "决策记录": "用户拍板的非显然选择",
    "其他": "兜底",
}

DEFAULT_STORE = Path(".philosophy") / "agent-memory"
DEFAULT_LINK = "agent-memory"
LOCAL_FILENAME = "LOCAL.md"

LOCAL_HEADER = (
    "# 本机专属规则\n\n"
    "<!-- 只写本机环境信息（私有 skill 包路径、凭据位置、本机脚本入口），不放行为偏好。 -->\n"
)

BLOCK_BEGIN = "<!-- memory:begin -->"
BLOCK_END = "<!-- memory:end -->"

OK = "ok"
MISSING = "missing"
CONFLICT = "conflict"
SKIPPED = "skipped"
DISABLED = "disabled"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_CONFLICT = 2


class SetupError(RuntimeError):
    """无法继续的错误。"""


@dataclass
class Item:
    """一个待创建或检查的骨架元素。"""

    name: str
    path: Path
    kind: str  # file | dir
    text: str = ""
    status: str = MISSING
    action: str = "pending"
    backup: Path | None = None


@dataclass
class LocalState:
    """本机专属规则里记忆库段落的写入结果。"""

    path: Path
    status: str
    action: str


@dataclass
class LinkState:
    """可见入口的状态与动作。"""

    path: Path
    status: str
    action: str
    backup: Path | None = None


LOCAL_BLOCK = re.compile(r"<!-- memory:begin -->(.*?)<!-- memory:end -->", re.DOTALL)
LOCAL_PATH = re.compile(r"-\s*路径：`([^`]+)`")


def store_path(home: Path, custom: str | None) -> Path:
    if custom:
        path = Path(custom).expanduser()
        return path if path.is_absolute() else home / path
    local = home / ".agents" / LOCAL_FILENAME
    if local.is_file():
        try:
            text = local.read_text(encoding="utf-8")
        except OSError:
            text = ""
        block = LOCAL_BLOCK.search(text)
        if block:
            found = LOCAL_PATH.search(block.group(1))
            if found:
                return Path(found.group(1)).expanduser()
    return home / DEFAULT_STORE


def memory_index_text(categories: list[str]) -> str:
    lines = [
        "# 记忆库",
        "",
        "> 自动生成，勿手改。条目在 `entries/`，分类索引用 `index/<分类>.md`。",
        "",
    ]
    lines += [f"- **{name}**（0）— {CATEGORY_HINTS.get(name, '')}" for name in categories]
    return "\n".join(lines) + "\n"


def readme_text(store: Path) -> str:
    return (
        "# 记忆库\n\n"
        "跨 agent 共用、只记跨项目成立的内容。\n\n"
        f"- 位置：`{store}`\n"
        "- 条目：`entries/`，一条一文件\n"
        "- 分类目录：`MEMORY.md`；分类索引：`index/<分类>.md`；两者由 `agent-memory` 技能重新生成，勿手改\n"
        "- 归档：`archive/`，人工整理时移入，不自动删除\n"
    )


def config_payload(categories: list[str], link_name: str | None) -> dict:
    return {
        "version": 1,
        "categories": categories,
        "symlink": f"~/{link_name}" if link_name else None,
        "read_policy": "category-directory",
    }


def load_categories(store: Path) -> list[str] | None:
    """读取已有配置里的分类词表；读不到或不合法时返回 None。"""
    path = store / "config.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    categories = payload.get("categories")
    if not isinstance(categories, list) or not categories:
        return None
    if not all(isinstance(name, str) and name for name in categories):
        return None
    return categories


def _dump_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def skeleton(store: Path, categories: list[str], *, link_name: str | None) -> list[Item]:
    return [
        Item("memory", store / "MEMORY.md", "file", memory_index_text(categories)),
        Item("readme", store / "README.md", "file", readme_text(store)),
        Item(
            "config",
            store / "config.json",
            "file",
            _dump_json(config_payload(categories, link_name)),
        ),
        Item("index", store / "index", "dir"),
        Item("entries", store / "entries", "dir"),
        Item("archive", store / "archive", "dir"),
    ]


def backup_path(path: Path, now: datetime | None = None) -> Path:
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.name}.bak.{stamp}")
    index = 1
    while candidate.exists() or candidate.is_symlink():
        index += 1
        candidate = path.with_name(f"{path.name}.bak.{stamp}-{index}")
    return candidate


def backup_file(path: Path) -> Path:
    backup = backup_path(path)
    try:
        path.rename(backup)
    except OSError as exc:
        raise SetupError(f"备份 {path} 失败: {exc}") from exc
    return backup


def inspect_item(item: Item) -> Item:
    if item.kind == "dir":
        item.status = OK if item.path.is_dir() else MISSING
    else:
        item.status = OK if item.path.is_file() else MISSING
    item.action = "unchanged" if item.status == OK else "pending"
    return item


def _write_text(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".setup-tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise SetupError(f"写入 {path} 失败: {exc}") from exc


def _make_dir(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SetupError(f"创建目录 {path} 失败: {exc}") from exc


def update_config_categories(
    items: list[Item],
    categories: list[str],
    link_name: str | None,
    *,
    dry_run: bool,
) -> None:
    """显式传入分类词表时，把已有 config.json 更新过去（先备份）。"""
    config_item = next(item for item in items if item.name == "config")
    if config_item.status != OK or config_item.action != "unchanged":
        return
    if dry_run:
        config_item.action = "would-update"
        return
    config_item.backup = backup_file(config_item.path)
    _write_text(config_item.path, _dump_json(config_payload(categories, link_name)))
    config_item.action = "updated"


def apply_skeleton(items: list[Item], *, force: bool, dry_run: bool) -> None:
    for item in items:
        inspect_item(item)
        if item.kind == "dir":
            if item.status == MISSING:
                if not dry_run:
                    _make_dir(item.path)
                item.action = "would-create" if dry_run else "created"
            continue
        if item.status == OK and not force:
            continue
        if dry_run:
            item.action = "would-create" if item.status == MISSING else "would-rewrite"
            continue
        if item.status == OK:
            item.backup = backup_file(item.path)
        _write_text(item.path, item.text)
        item.action = "created" if item.status == MISSING else "rewritten"


def render_block(store: Path) -> str:
    return "\n".join(
        [
            BLOCK_BEGIN,
            "## 记忆库",
            "",
            f"- 路径：`{store}`",
            BLOCK_END,
        ]
    )


def upsert_block(text: str, block: str) -> str:
    """替换标记段；没有标记时追加到末尾。"""
    if BLOCK_BEGIN in text and BLOCK_END in text:
        start = text.index(BLOCK_BEGIN)
        end = text.index(BLOCK_END) + len(BLOCK_END)
        return text[:start] + block + text[end:]
    if not text:
        return block + "\n"
    separator = "\n" if text.endswith("\n") else "\n\n"
    return text + separator + block + "\n"


def local_path(home: Path) -> Path:
    return home / ".agents" / LOCAL_FILENAME


def sync_local(home: Path, store: Path, *, dry_run: bool) -> LocalState:
    path = local_path(home)
    existed = path.is_file()
    try:
        text = path.read_text(encoding="utf-8") if existed else LOCAL_HEADER
    except OSError as exc:
        raise SetupError(f"无法读取 {path}: {exc}") from exc
    updated = upsert_block(text, render_block(store))
    if updated == text:
        return LocalState(path, OK, "unchanged")
    if not dry_run:
        _write_text(path, updated)
    return LocalState(path, OK, "updated" if existed else "created")


def _same_path(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve()
    except OSError:
        return left.absolute() == right.absolute()


def inspect_link(home: Path, link_name: str | None, store: Path) -> LinkState:
    if link_name is None:
        return LinkState(Path(), DISABLED, "disabled")
    path = home / link_name
    if path.is_symlink():
        try:
            raw = os.readlink(path)
        except OSError as exc:
            raise SetupError(f"无法读取链接 {path}: {exc}") from exc
        target = Path(raw)
        if not target.is_absolute():
            target = path.parent / target
        if _same_path(target, store):
            return LinkState(path, OK, "unchanged")
        return LinkState(path, CONFLICT, "conflict")
    if path.exists():
        return LinkState(path, CONFLICT, "conflict")
    return LinkState(path, MISSING, "pending")


def _is_windows() -> bool:
    return os.name == "nt"


def _make_junction(store: Path, link_path: Path) -> bool:
    """Windows 上免管理员权限的目录联结，指向同一份数据。"""
    try:
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(store)],
            capture_output=True,
            text=True,
        )
    except OSError:
        return False
    return result.returncode == 0


def _make_link(store: Path, link_path: Path) -> bool:
    """先建软链，Windows 上失败再试目录联结；都不行就放弃，绝不复制。"""
    try:
        os.symlink(store, link_path)
        return True
    except OSError:
        pass
    if not _is_windows():
        return False
    return _make_junction(store, link_path)


def apply_link(
    home: Path,
    link_name: str | None,
    store: Path,
    *,
    force: bool,
    dry_run: bool,
) -> LinkState:
    state = inspect_link(home, link_name, store)
    if state.status in (OK, DISABLED):
        return state
    if state.status == CONFLICT and not force:
        return state
    if dry_run:
        action = "would-replace" if state.status == CONFLICT else "would-create"
        return LinkState(state.path, state.status, action)

    # 先在新名字上建链，成功后再替换原文件；建不成时原文件原地不动。
    tmp = state.path.with_name(state.path.name + ".setup-tmp")
    try:
        state.path.parent.mkdir(parents=True, exist_ok=True)
        tmp.unlink(missing_ok=True)
    except OSError as exc:
        raise SetupError(f"准备 {state.path} 失败: {exc}") from exc
    if not _make_link(store, tmp):
        return LinkState(state.path, SKIPPED, "skipped")

    try:
        if state.path.exists() or state.path.is_symlink():
            state.backup = backup_path(state.path)
            state.path.rename(state.backup)
        os.replace(tmp, state.path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise SetupError(f"创建 {state.path} 失败: {exc}") from exc
    state.action = "replaced" if state.backup else "created"
    return state


def build_report(
    command: str,
    home: Path,
    store: Path,
    items: list[Item],
    *,
    local: LocalState,
    link: LinkState,
    dry_run: bool,
    changed: bool,
    exit_code: int = EXIT_OK,
) -> dict:
    return {
        "command": command,
        "home": str(home),
        "store": str(store),
        "dry_run": dry_run,
        "ok": exit_code == EXIT_OK,
        "changed": changed,
        "exit_code": exit_code,
        "results": [
            {
                "name": item.name,
                "path": str(item.path),
                "kind": item.kind,
                "status": item.status,
                "action": item.action,
                "backup": str(item.backup) if item.backup else None,
            }
            for item in items
        ],
        "local": {
            "path": str(local.path),
            "status": local.status,
            "action": local.action,
        },
        "link": {
            "path": str(link.path) if link.status != DISABLED else None,
            "status": link.status,
            "action": link.action,
            "backup": str(link.backup) if link.backup else None,
        },
    }


def print_human(report: dict) -> None:
    if report["command"] == "import-claude":
        print(f"store: {report['store']}")
        print(
            f"已导入: {report['imported']}  跳过: {len(report['skipped'])}  "
            f"合并: {len(report['merged'])}"
        )
        for item in report["skipped"]:
            print(f"  [跳过] {item['source']} — {item['reason']}")
        if report["review"]:
            print(f"审核清单: {report['review']}")
        if report.get("next"):
            print(f"下一步: {report['next']}")
        print(f"ok: {str(report['ok']).lower()}  changed: {str(report['changed']).lower()}")
        return
    print(f"store: {report['store']}")
    if report["dry_run"]:
        print("dry-run: 未做任何修改")
    for item in report["results"]:
        line = f"[{item['action']}] {item['name']}: {item['path']}"
        if item["backup"]:
            line += f"  备份: {item['backup']}"
        print(line)
    local = report["local"]
    print(f"[{local['action']}] local: {local['path']}")
    link = report["link"]
    line = f"[{link['action']}] link: {link['path']}"
    if link["status"] == SKIPPED:
        line += " — 软链不可用，已跳过（不降级为复制）"
    if link["backup"]:
        line += f"  备份: {link['backup']}"
    print(line)
    if not report["ok"]:
        print("存在冲突：确认后用 --force 备份并接管。")
    print(f"ok: {str(report['ok']).lower()}  changed: {str(report['changed']).lower()}")


def run_install(
    home: Path,
    *,
    custom: str | None = None,
    categories: list[str] | None = None,
    link_name: str | None = DEFAULT_LINK,
    force: bool = False,
    dry_run: bool = False,
    command: str = "install",
) -> dict:
    store = store_path(home, custom)
    explicit_categories = categories
    categories = categories or load_categories(store) or DEFAULT_CATEGORIES
    items = skeleton(store, categories, link_name=link_name)
    link_state = inspect_link(home, link_name, store)

    if link_state.status == CONFLICT and not force:
        pending_local = LocalState(local_path(home), MISSING, "pending")
        return build_report(
            command,
            home,
            store,
            items,
            local=pending_local,
            link=link_state,
            dry_run=dry_run,
            changed=False,
            exit_code=EXIT_CONFLICT,
        )

    apply_skeleton(items, force=force, dry_run=dry_run)
    if explicit_categories and explicit_categories != (load_categories(store) or []):
        update_config_categories(items, explicit_categories, link_name, dry_run=dry_run)
    local = sync_local(home, store, dry_run=dry_run)
    link = apply_link(home, link_name, store, force=force, dry_run=dry_run)
    changed = not dry_run and (
        any(item.action in ("created", "rewritten", "updated") for item in items)
        or local.action in ("created", "updated")
        or link.action in ("created", "replaced")
    )
    return build_report(
        command,
        home,
        store,
        items,
        local=local,
        link=link,
        dry_run=dry_run,
        changed=changed,
    )


def run_sync(
    home: Path,
    *,
    custom: str | None = None,
    link_name: str | None = DEFAULT_LINK,
    dry_run: bool = False,
) -> dict:
    return run_install(
        home,
        custom=custom,
        link_name=link_name,
        force=False,
        dry_run=dry_run,
        command="sync",
    )


def inspect_local(home: Path, store: Path) -> LocalState:
    path = local_path(home)
    if not path.is_file():
        return LocalState(path, MISSING, "missing")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SetupError(f"无法读取 {path}: {exc}") from exc
    if render_block(store) in text:
        return LocalState(path, OK, "unchanged")
    return LocalState(path, MISSING, "missing")


def run_status(
    home: Path,
    *,
    custom: str | None = None,
    link_name: str | None = DEFAULT_LINK,
) -> dict:
    store = store_path(home, custom)
    items = skeleton(store, DEFAULT_CATEGORIES, link_name=link_name)
    for item in items:
        inspect_item(item)
    local = inspect_local(home, store)
    link = inspect_link(home, link_name, store)
    ok = (
        all(item.status == OK for item in items)
        and local.status == OK
        and link.status in (OK, DISABLED, SKIPPED)
    )
    return build_report(
        "status",
        home,
        store,
        items,
        local=local,
        link=link,
        dry_run=False,
        changed=False,
        exit_code=EXIT_OK if ok else EXIT_ERROR,
    )


def remove_block(text: str) -> str:
    if BLOCK_BEGIN not in text or BLOCK_END not in text:
        return text
    start = text.index(BLOCK_BEGIN)
    end = text.index(BLOCK_END) + len(BLOCK_END)
    head = text[:start].rstrip("\n")
    tail = text[end:].lstrip("\n")
    parts = [part for part in (head, tail) if part]
    return "\n\n".join(parts) + ("\n" if parts else "")


def run_uninstall(
    home: Path,
    *,
    custom: str | None = None,
    link_name: str | None = DEFAULT_LINK,
    purge: bool = False,
    yes: bool = False,
    dry_run: bool = False,
) -> dict:
    if purge and not yes:
        raise SetupError("--purge 会删除整个记忆库，请同时加 --yes 确认。")

    store = store_path(home, custom)
    items = skeleton(store, DEFAULT_CATEGORIES, link_name=link_name)
    for item in items:
        inspect_item(item)
        item.action = "kept" if item.status == OK else "left"

    local = LocalState(local_path(home), MISSING, "left")
    if local.path.is_file():
        try:
            text = local.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SetupError(f"无法读取 {local.path}: {exc}") from exc
        stripped = remove_block(text)
        if stripped != text:
            if not dry_run:
                _write_text(local.path, stripped)
            local = LocalState(local.path, OK, "removed")

    link = inspect_link(home, link_name, store)
    if link.status == OK:
        if not dry_run:
            try:
                link.path.unlink()
            except OSError as exc:
                raise SetupError(f"删除 {link.path} 失败: {exc}") from exc
        link = LinkState(link.path, MISSING, "removed")
    elif link.status == CONFLICT:
        link = LinkState(link.path, CONFLICT, "left")
    elif link.status == MISSING:
        link = LinkState(link.path, MISSING, "left")

    if purge and store.exists():
        if not dry_run:
            try:
                shutil.rmtree(store)
            except OSError as exc:
                raise SetupError(f"删除 {store} 失败: {exc}") from exc
        for item in items:
            item.action = "purged"
            item.status = MISSING

    changed = not dry_run and (
        local.action == "removed" or link.action == "removed" or (purge and not store.exists())
    )
    return build_report(
        "uninstall",
        home,
        store,
        items,
        local=local,
        link=link,
        dry_run=dry_run,
        changed=changed,
    )


TYPE_TO_CATEGORY = {
    "feedback": "协作方式",
    "user": "用户画像",
    "reference": "领域知识",
}

CREDENTIAL_PATTERN = re.compile(r"(?i)token|password|secret|api[\s_-]?key|密码|凭据")

MIN_BODY_LENGTH = 8


def slugify(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    return slug or "entry"


def legacy_fields(text: str) -> tuple[dict[str, str], str]:
    """解析 Claude 内置记忆的 frontmatter：扁平字段 + metadata.type。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text.strip()
    end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)
    if end is None:
        return {}, text.strip()
    fields: dict[str, str] = {}
    in_meta = False
    for line in lines[1:end]:
        if line.strip() == "metadata:":
            in_meta = True
            continue
        if in_meta and line[:1] in (" ", "\t"):
            key, _, value = line.strip().partition(":")
            if key == "type":
                fields["type"] = value.strip()
            continue
        in_meta = False
        if ":" in line:
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip().strip('"')
    return fields, "\n".join(lines[end + 1 :]).strip()


def project_from_transcript(project_dir: Path) -> Path | None:
    for path in sorted(project_dir.glob("*.jsonl")):
        try:
            with path.open(encoding="utf-8", errors="ignore") as handle:
                for line in handle:
                    try:
                        payload = json.loads(line)
                    except ValueError:
                        continue
                    cwd = payload.get("cwd")
                    if cwd:
                        return Path(cwd)
        except OSError:
            continue
    return None


def load_registry(claude_home: Path) -> dict[str, Path]:
    path = claude_home / ".claude.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    projects = payload.get("projects")
    if not isinstance(projects, dict):
        return {}
    return {re.sub(r"[^A-Za-z0-9]", "-", str(key)): Path(key) for key in projects}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def _bigrams(text: str) -> set[str]:
    return {text[index : index + 2] for index in range(len(text) - 1)}


def similar(left: str, right: str) -> bool:
    a, b = _normalize(left), _normalize(right)
    if not a or not b:
        return False
    if a == b:
        return True
    grams_a, grams_b = _bigrams(a), _bigrams(b)
    if not grams_a or not grams_b:
        return a == b
    return len(grams_a & grams_b) / len(grams_a | grams_b) >= 0.75


def review_text(records: list[dict[str, str]]) -> str:
    lines = [
        "# 迁移审核",
        "",
        f"导入 {len(records)} 条。回复编号即可删除，例如「删 2、3」；处理完删除本文件。",
        "",
    ]
    for index, record in enumerate(records, start=1):
        lines.append(f"{index}. `{record['entry']}` ← `{record['source']}`")
        lines.append(f"   分类：{record['category']} · 摘要：{record['description']}")
    return "\n".join(lines) + "\n"


def import_claude(store: Path, claude_home: Path, *, dry_run: bool = False) -> dict:
    projects_dir = claude_home / ".claude" / "projects"
    registry = load_registry(claude_home)
    categories = load_categories(store) or DEFAULT_CATEGORIES
    today = date.today().isoformat()

    used = {path.stem for path in (store / "entries").glob("*.md")}
    candidates: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    merged: list[dict[str, str]] = []

    project_dirs = sorted(projects_dir.glob("*")) if projects_dir.is_dir() else []
    for project_dir in project_dirs:
        root = project_from_transcript(project_dir)
        if root is None or not root.is_dir():
            root = registry.get(project_dir.name, root)
        for path in sorted((project_dir / "memory").glob("*.md")):
            if path.name == "MEMORY.md":
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError as exc:
                skipped.append({"source": str(path), "reason": f"无法读取：{exc}"})
                continue
            fields, body = legacy_fields(text)
            kind = fields.get("type", "")
            if kind == "project":
                skipped.append({"source": str(path), "reason": "项目级条目按设计不迁移"})
                continue
            mapped = TYPE_TO_CATEGORY.get(kind)
            if mapped is None:
                skipped.append({"source": str(path), "reason": f"未知类型：{kind or '无'}"})
                continue
            if CREDENTIAL_PATTERN.search(text):
                skipped.append({"source": str(path), "reason": "疑似凭据，跳过"})
                continue
            if root is None:
                skipped.append({"source": str(path), "reason": "无法确定项目路径"})
                continue
            if not root.is_dir():
                skipped.append({"source": str(path), "reason": f"项目目录已不存在：{root}"})
                continue
            if len(body) < MIN_BODY_LENGTH:
                skipped.append({"source": str(path), "reason": "正文为空或过短"})
                continue

            description = fields.get("description", "").strip() or body.splitlines()[0]
            duplicate = next(
                (item for item in candidates if similar(item["description"], description)),
                None,
            )
            if duplicate is not None:
                merged.append({"source": str(path), "into": duplicate["entry"]})
                continue

            base = slugify(fields.get("name") or path.stem)
            name = base
            suffix = 2
            while name in used:
                name = f"{base}-{suffix}"
                suffix += 1
            used.add(name)

            category = (
                mapped
                if mapped in categories
                else ("其他" if "其他" in categories else categories[0])
            )
            candidates.append(
                {
                    "name": name,
                    "description": description,
                    "category": category,
                    "body": body,
                    "source": str(path),
                    "entry": f"entries/{name}.md",
                }
            )

    if not dry_run and candidates:
        for item in candidates:
            content = (
                "---\n"
                f"name: {item['name']}\n"
                f"description: {item['description']}\n"
                f"category: {item['category']}\n"
                "tags: [imported]\n"
                f"created: {today}\n"
                f"updated: {today}\n"
                "---\n\n"
                f"{item['body']}\n"
            )
            _write_text(store / "entries" / f"{item['name']}.md", content)
        _write_text(
            store / "REVIEW.md",
            review_text(
                [
                    {
                        "entry": item["entry"],
                        "source": item["source"],
                        "category": item["category"],
                        "description": item["description"],
                    }
                    for item in candidates
                ]
            ),
        )

    return {
        "command": "import-claude",
        "store": str(store),
        "dry_run": dry_run,
        "ok": True,
        "changed": not dry_run and bool(candidates),
        "imported": len(candidates),
        "entries": [item["entry"] for item in candidates],
        "skipped": skipped,
        "merged": merged,
        "review": str(store / "REVIEW.md") if candidates and not dry_run else None,
        "next": (
            "运行 agent-memory 技能的 mem.py reindex 重建索引"
            if candidates and not dry_run
            else None
        ),
        "exit_code": EXIT_OK,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="setup_memory.py",
        description="初始化与维护跨 agent 的全局记忆库。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    install = subparsers.add_parser("install")
    install.add_argument("--path", help="记忆库位置，默认 ~/.philosophy/agent-memory")
    install.add_argument("--categories", nargs="+", help="分类词表")
    install.add_argument("--no-link", action="store_true", help="不建可见入口")
    install.add_argument("--force", action="store_true", help="备份并重写已有文件")
    install.add_argument("--dry-run", action="store_true", help="只预览，不修改")
    install.add_argument("--json", action="store_true", help="输出 JSON")

    sync = subparsers.add_parser("sync")
    sync.add_argument("--path", help="记忆库位置")
    sync.add_argument("--no-link", action="store_true", help="不建可见入口")
    sync.add_argument("--dry-run", action="store_true", help="只预览，不修改")
    sync.add_argument("--json", action="store_true", help="输出 JSON")

    status = subparsers.add_parser("status")
    status.add_argument("--path", help="记忆库位置")
    status.add_argument("--no-link", action="store_true", help="不检查可见入口")
    status.add_argument("--json", action="store_true", help="输出 JSON")

    uninstall = subparsers.add_parser("uninstall")
    uninstall.add_argument("--path", help="记忆库位置")
    uninstall.add_argument("--no-link", action="store_true", help="不处理可见入口")
    uninstall.add_argument("--purge", action="store_true", help="删除整个记忆库")
    uninstall.add_argument("--yes", action="store_true", help="确认删除")
    uninstall.add_argument("--dry-run", action="store_true", help="只预览，不修改")
    uninstall.add_argument("--json", action="store_true", help="输出 JSON")

    importer = subparsers.add_parser("import-claude")
    importer.add_argument("--path", help="记忆库位置")
    importer.add_argument("--claude-home", help="Claude Code 配置所在的主目录，默认当前用户主目录")
    importer.add_argument("--dry-run", action="store_true", help="只出清单，不写文件")
    importer.add_argument("--json", action="store_true", help="输出 JSON")

    return parser


def main(argv: list[str] | None = None, *, home: Path | None = None) -> int:
    args = build_parser().parse_args(argv)
    home_path = Path(home) if home is not None else Path.home()
    link_name = None if getattr(args, "no_link", False) else DEFAULT_LINK

    try:
        if args.command == "status":
            report = run_status(home_path, custom=args.path, link_name=link_name)
        elif args.command == "sync":
            report = run_sync(
                home_path,
                custom=args.path,
                link_name=link_name,
                dry_run=args.dry_run,
            )
        elif args.command == "uninstall":
            report = run_uninstall(
                home_path,
                custom=args.path,
                link_name=link_name,
                purge=args.purge,
                yes=args.yes,
                dry_run=args.dry_run,
            )
        elif args.command == "import-claude":
            claude_home = Path(args.claude_home).expanduser() if args.claude_home else home_path
            report = import_claude(
                store_path(home_path, args.path),
                claude_home,
                dry_run=args.dry_run,
            )
        else:
            report = run_install(
                home_path,
                custom=args.path,
                categories=args.categories,
                link_name=link_name,
                force=args.force,
                dry_run=args.dry_run,
            )
    except SetupError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_human(report)
    return report["exit_code"]


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
