#!/usr/bin/env python3
"""记忆条目的索引生成、校验与检索。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_STORE = Path(".philosophy") / "agent-memory"

CATEGORY_HINTS = {
    "用户画像": "角色、专长、语言与表达偏好",
    "协作方式": "怎么配合：边界、确认习惯、要避免的做法",
    "工具与环境": "本机工具、命令、路径、平台差异",
    "领域知识": "行业/业务里稳定成立的结论",
    "决策记录": "用户拍板的非显然选择",
    "其他": "兜底",
}

REQUIRED_FIELDS = ("name", "description", "category")

AUTOGEN_NOTE = "> 自动生成，勿手改。"

EXIT_OK = 0
EXIT_ERROR = 1


class MemError(RuntimeError):
    """无法继续的错误。"""


@dataclass
class Entry:
    """一条记忆条目。"""

    name: str
    description: str
    category: str
    path: Path
    tags: list[str] = field(default_factory=list)
    updated: str = ""
    body: str = ""
    problems: list[str] = field(default_factory=list)


LOCAL_BLOCK = re.compile(r"<!-- memory:begin -->(.*?)<!-- memory:end -->", re.DOTALL)
LOCAL_PATH = re.compile(r"-\s*路径：`([^`]+)`")


def store_path(home: Path, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser()
        return path if path.is_absolute() else home / path
    local = home / ".agents" / "LOCAL.md"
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


def load_categories(store: Path) -> list[str]:
    path = store / "config.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MemError(f"无法读取 {path}: {exc}") from exc
    categories = payload.get("categories")
    if not isinstance(categories, list) or not categories:
        raise MemError(f"{path} 里没有可用的 categories")
    return [str(name) for name in categories]


def split_frontmatter(text: str) -> tuple[dict[str, str], str] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            fields: dict[str, str] = {}
            for line in lines[1:index]:
                if ":" not in line:
                    continue
                key, _, value = line.partition(":")
                fields[key.strip()] = value.strip().strip('"')
            return fields, "\n".join(lines[index + 1 :]).strip()
    return None


def parse_tags(raw: str) -> list[str]:
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [item.strip().strip('"') for item in raw.split(",") if item.strip()]


def load_entry(path: Path) -> Entry:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MemError(f"无法读取 {path}: {exc}") from exc
    parsed = split_frontmatter(text)
    if parsed is None:
        return Entry(
            name=path.stem,
            description="",
            category="",
            path=path,
            body=text.strip(),
            problems=["缺少 frontmatter"],
        )
    fields, body = parsed
    problems = [f"缺少字段 {key}" for key in REQUIRED_FIELDS if not fields.get(key)]
    name = fields.get("name", path.stem)
    if name != path.stem:
        problems.append(f"name（{name}）与文件名（{path.stem}）不一致")
    return Entry(
        name=name,
        description=fields.get("description", ""),
        category=fields.get("category", ""),
        path=path,
        tags=parse_tags(fields.get("tags", "")),
        updated=fields.get("updated", ""),
        body=body,
        problems=problems,
    )


def load_entries(store: Path) -> list[Entry]:
    entries_dir = store / "entries"
    if not entries_dir.is_dir():
        return []
    return [load_entry(path) for path in sorted(entries_dir.glob("*.md"))]


def valid_entries(store: Path) -> list[Entry]:
    return [entry for entry in load_entries(store) if not entry.problems]


def memory_index_text(categories: list[str], counts: dict[str, int]) -> str:
    lines = [
        "# 记忆库",
        "",
        f"{AUTOGEN_NOTE}条目在 `entries/`，分类索引用 `index/<分类>.md`。",
        "",
    ]
    lines += [
        f"- **{name}**（{counts.get(name, 0)}）— {CATEGORY_HINTS.get(name, '')}"
        for name in categories
    ]
    return "\n".join(lines) + "\n"


def category_index_text(category: str, entries: list[Entry]) -> str:
    lines = [f"# {category}", "", AUTOGEN_NOTE, ""]
    for entry in sorted(entries, key=lambda item: (item.updated, item.name), reverse=True):
        tags = " ".join(f"`#{tag}`" for tag in entry.tags)
        suffix = f" — {tags}" if tags else ""
        lines.append(
            f"- [{entry.description}](../entries/{entry.path.name}){suffix} · {entry.updated}"
        )
    return "\n".join(lines) + "\n"


def write_if_changed(path: Path, text: str) -> bool:
    if path.is_file():
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except OSError:
            pass
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise MemError(f"写入 {path} 失败: {exc}") from exc
    return True


def reindex(store: Path) -> dict:
    categories = load_categories(store)
    entries = valid_entries(store)
    counts: dict[str, int] = dict.fromkeys(categories, 0)
    grouped: dict[str, list[Entry]] = {name: [] for name in categories}
    for entry in entries:
        if entry.category in counts:
            counts[entry.category] += 1
            grouped[entry.category].append(entry)

    changed = write_if_changed(store / "MEMORY.md", memory_index_text(categories, counts))

    written: set[str] = set()
    index_dir = store / "index"
    for category, items in grouped.items():
        if not items:
            continue
        filename = f"{category}.md"
        written.add(filename)
        changed = (
            write_if_changed(index_dir / filename, category_index_text(category, items)) or changed
        )

    if index_dir.is_dir():
        for path in index_dir.glob("*.md"):
            if path.name not in written:
                try:
                    path.unlink()
                except OSError as exc:
                    raise MemError(f"删除 {path} 失败: {exc}") from exc
                changed = True

    return {
        "command": "reindex",
        "store": str(store),
        "ok": True,
        "changed": changed,
        "entries": len(entries),
        "categories": counts,
        "exit_code": EXIT_OK,
    }


LINK_PATTERN = re.compile(r"\]\(\.\./entries/([^)]+)\)")


def verify(store: Path) -> dict:
    categories = load_categories(store)
    entries = load_entries(store)
    issues: list[dict[str, str]] = []
    indexed: set[str] = set()

    index_dir = store / "index"
    if index_dir.is_dir():
        for path in sorted(index_dir.glob("*.md")):
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                raise MemError(f"无法读取 {path}: {exc}") from exc
            for target in LINK_PATTERN.findall(text):
                indexed.add(target)
                if not (store / "entries" / target).is_file():
                    issues.append(
                        {"entry": path.name, "problem": f"索引行指向不存在的条目：{target}"}
                    )
            if path.stem not in categories:
                issues.append({"entry": path.name, "problem": f"分类不在词表里：{path.stem}"})

    for entry in entries:
        for problem in entry.problems:
            issues.append({"entry": entry.path.name, "problem": problem})
        if entry.category and entry.category not in categories:
            issues.append(
                {"entry": entry.path.name, "problem": f"分类不在词表里：{entry.category}"}
            )
        elif not entry.problems and entry.path.name not in indexed:
            issues.append({"entry": entry.path.name, "problem": "条目未被任何分类索引收录"})

    ok = not issues
    return {
        "command": "verify",
        "store": str(store),
        "ok": ok,
        "changed": False,
        "issues": issues,
        "exit_code": EXIT_OK if ok else EXIT_ERROR,
    }


def entry_payload(entry: Entry) -> dict:
    return {
        "name": entry.name,
        "description": entry.description,
        "category": entry.category,
        "tags": entry.tags,
        "updated": entry.updated,
        "path": str(entry.path),
    }


def search(
    store: Path,
    query: str,
    *,
    category: str | None = None,
    tag: str | None = None,
) -> dict:
    needle = query.casefold()
    results = []
    for entry in valid_entries(store):
        if category and entry.category != category:
            continue
        if tag and tag not in entry.tags:
            continue
        haystack = " ".join(
            [entry.name, entry.description, entry.category, *entry.tags, entry.body]
        ).casefold()
        if needle and needle not in haystack:
            continue
        results.append(entry)
    results.sort(key=lambda item: (item.updated, item.name), reverse=True)
    return {
        "command": "search",
        "store": str(store),
        "ok": True,
        "changed": False,
        "results": [entry_payload(entry) for entry in results],
        "exit_code": EXIT_OK,
    }


def list_entries(store: Path, *, category: str | None = None) -> dict:
    results = [
        entry for entry in valid_entries(store) if not category or entry.category == category
    ]
    results.sort(key=lambda item: (item.updated, item.name), reverse=True)
    return {
        "command": "list",
        "store": str(store),
        "ok": True,
        "changed": False,
        "results": [entry_payload(entry) for entry in results],
        "exit_code": EXIT_OK,
    }


def archive(store: Path, name: str) -> dict:
    source = store / "entries" / f"{name}.md"
    if not source.is_file():
        raise MemError(f"没有名为 {name} 的条目")
    target = store / "archive" / source.name
    if target.exists():
        raise MemError(f"归档里已有同名条目：{target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        source.rename(target)
    except OSError as exc:
        raise MemError(f"移动 {source} 失败: {exc}") from exc
    reindex(store)
    return {
        "command": "archive",
        "store": str(store),
        "ok": True,
        "changed": True,
        "entry": name,
        "path": str(target),
        "exit_code": EXIT_OK,
    }


def remove(store: Path, names: list[str]) -> dict:
    removed: list[str] = []
    missing: list[str] = []
    for name in names:
        path = store / "entries" / f"{name}.md"
        if not path.is_file():
            missing.append(name)
            continue
        try:
            path.unlink()
        except OSError as exc:
            raise MemError(f"删除 {path} 失败: {exc}") from exc
        removed.append(name)
    if removed:
        reindex(store)
    ok = not missing
    return {
        "command": "remove",
        "store": str(store),
        "ok": ok,
        "changed": bool(removed),
        "removed": removed,
        "missing": missing,
        "exit_code": EXIT_OK if ok else EXIT_ERROR,
    }


def _add_store(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--store", help="记忆库位置；缺省读本机专属规则，再缺省用默认路径")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mem.py",
        description="记忆条目的索引生成、校验与检索。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    reindex = subparsers.add_parser("reindex")
    _add_store(reindex)
    reindex.add_argument("--json", action="store_true", help="输出 JSON")

    verify_cmd = subparsers.add_parser("verify")
    _add_store(verify_cmd)
    verify_cmd.add_argument("--json", action="store_true", help="输出 JSON")

    search_cmd = subparsers.add_parser("search")
    _add_store(search_cmd)
    search_cmd.add_argument("query", help="关键词")
    search_cmd.add_argument("--category", help="只看某个分类")
    search_cmd.add_argument("--tag", help="只看带某个标签的条目")
    search_cmd.add_argument("--json", action="store_true", help="输出 JSON")

    list_cmd = subparsers.add_parser("list")
    _add_store(list_cmd)
    list_cmd.add_argument("--category", help="只看某个分类")
    list_cmd.add_argument("--json", action="store_true", help="输出 JSON")

    archive_cmd = subparsers.add_parser("archive")
    _add_store(archive_cmd)
    archive_cmd.add_argument("name", help="条目名")
    archive_cmd.add_argument("--json", action="store_true", help="输出 JSON")

    remove_cmd = subparsers.add_parser("remove")
    _add_store(remove_cmd)
    remove_cmd.add_argument("names", nargs="+", help="要删除的条目名")
    remove_cmd.add_argument("--json", action="store_true", help="输出 JSON")

    return parser


def print_human(report: dict) -> None:
    print(f"store: {report['store']}")
    if report["command"] in ("search", "list"):
        for item in report["results"]:
            print(f"  {item['name']} [{item['category']}] — {item['description']} ({item['path']})")
    elif report["command"] == "verify":
        for issue in report["issues"]:
            print(f"  [{issue['entry']}] {issue['problem']}")
    elif report["command"] == "archive":
        print(f"  已归档: {report['path']}")
    elif report["command"] == "remove":
        for name in report["removed"]:
            print(f"  已删除: {name}")
        for name in report["missing"]:
            print(f"  未找到: {name}")
    else:
        for name, count in report["categories"].items():
            print(f"  {name}: {count}")
    print(f"ok: {str(report['ok']).lower()}  changed: {str(report['changed']).lower()}")


def main(argv: list[str] | None = None, *, home: Path | None = None) -> int:
    args = build_parser().parse_args(argv)
    home_path = Path(home) if home is not None else Path.home()
    store = store_path(home_path, args.store)

    try:
        if args.command == "verify":
            report = verify(store)
        elif args.command == "search":
            report = search(store, args.query, category=args.category, tag=args.tag)
        elif args.command == "list":
            report = list_entries(store, category=args.category)
        elif args.command == "archive":
            report = archive(store, args.name)
        elif args.command == "remove":
            report = remove(store, args.names)
        else:
            report = reindex(store)
    except MemError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_human(report)
    return report["exit_code"]


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
