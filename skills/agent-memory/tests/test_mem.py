from __future__ import annotations

import json
from pathlib import Path

import mem

CATEGORIES = ["用户画像", "协作方式", "工具与环境", "领域知识", "决策记录", "其他"]


def make_store(tmp_path: Path, categories: list[str] | None = None) -> Path:
    store = tmp_path / "store"
    (store / "entries").mkdir(parents=True)
    (store / "index").mkdir()
    (store / "archive").mkdir()
    config = {
        "version": 1,
        "categories": categories or CATEGORIES,
        "symlink": None,
        "read_policy": "category-directory",
    }
    (store / "config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    return store


def write_entry(
    store: Path,
    name: str,
    *,
    description: str = "一句话描述",
    category: str = "协作方式",
    tags: tuple[str, ...] = (),
    body: str = "正文内容。",
    updated: str = "2026-12-06",
    frontmatter: bool = True,
) -> Path:
    lines = []
    if frontmatter:
        lines = [
            "---",
            f"name: {name}",
            f"description: {description}",
            f"category: {category}",
            f"tags: [{', '.join(tags)}]",
            f"created: {updated}",
            f"updated: {updated}",
            "---",
            "",
        ]
    path = store / "entries" / f"{name}.md"
    path.write_text("\n".join(lines) + body + "\n", encoding="utf-8")
    return path


def run(capsys, argv: list[str], home: Path) -> tuple[int, dict]:
    code = mem.main(argv, home=home)
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip().startswith("{") else {}


def test_reindex_builds_category_directory(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "edit-scope", description="只动点名文件")
    write_entry(store, "edit-scope-2", description="另一条")
    write_entry(store, "profile", category="用户画像", description="用户偏好中文")

    code, _ = run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_OK
    directory = (store / "MEMORY.md").read_text(encoding="utf-8")
    assert "自动生成，勿手改" in directory
    assert "**协作方式**（2）" in directory
    assert "**用户画像**（1）" in directory
    assert "**工具与环境**（0）" in directory
    index = (store / "index" / "协作方式.md").read_text(encoding="utf-8")
    assert "只动点名文件" in index
    assert "edit-scope.md" in index
    assert "2026-12-06" in index
    profile_index = store / "index" / "用户画像.md"
    assert "用户偏好中文" in profile_index.read_text(encoding="utf-8")


def test_reindex_removes_stale_index_files(tmp_path, capsys):
    store = make_store(tmp_path)
    stale = store / "index" / "决策记录.md"
    stale.write_text("# 旧的\n", encoding="utf-8")

    code, _ = run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_OK
    assert not stale.exists()


def test_reindex_reports_entry_count(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "one")

    code, report = run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_OK
    assert report["entries"] == 1
    assert report["categories"]["协作方式"] == 1


def test_verify_passes_on_consistent_store(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "one")
    run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)

    code, report = run(capsys, ["verify", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_OK
    assert report["ok"] is True
    assert report["issues"] == []


def test_verify_flags_invalid_category(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "odd", category="不存在分类")
    run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)

    code, report = run(capsys, ["verify", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_ERROR
    assert any("不存在分类" in issue["problem"] for issue in report["issues"])


def test_verify_flags_missing_frontmatter(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "bare", frontmatter=False, body="只有正文")

    code, report = run(capsys, ["verify", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_ERROR
    assert any("frontmatter" in issue["problem"] for issue in report["issues"])


def test_verify_flags_name_mismatch(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "file-name")
    text = (store / "entries" / "file-name.md").read_text(encoding="utf-8")
    (store / "entries" / "file-name.md").write_text(
        text.replace("name: file-name", "name: other-name"), encoding="utf-8"
    )

    code, report = run(capsys, ["verify", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_ERROR
    assert any("不一致" in issue["problem"] for issue in report["issues"])


def test_verify_flags_orphan_index_line(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "real")
    run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)
    index = store / "index" / "协作方式.md"
    index.write_text(
        index.read_text(encoding="utf-8") + "- [幽灵](../entries/ghost.md) · 2026-12-06\n",
        encoding="utf-8",
    )

    code, report = run(capsys, ["verify", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_ERROR
    assert any("ghost.md" in issue["problem"] for issue in report["issues"])


def test_verify_flags_entry_missing_from_index(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "one")
    run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)
    write_entry(store, "two")

    code, report = run(capsys, ["verify", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_ERROR
    assert any("two" in issue["entry"] for issue in report["issues"])


def test_search_matches_description_body_and_name(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "edit-scope", description="只动点名文件")
    write_entry(
        store, "pip-mirror", category="工具与环境", description="镜像", body="必须走代理镜像"
    )
    write_entry(store, "unrelated", description="另一件事")

    code, report = run(capsys, ["search", "点名", "--store", str(store), "--json"], tmp_path)
    assert code == mem.EXIT_OK
    assert [item["name"] for item in report["results"]] == ["edit-scope"]

    code, report = run(capsys, ["search", "代理", "--store", str(store), "--json"], tmp_path)
    assert [item["name"] for item in report["results"]] == ["pip-mirror"]

    code, report = run(capsys, ["search", "UNRELATED", "--store", str(store), "--json"], tmp_path)
    assert [item["name"] for item in report["results"]] == ["unrelated"]


def test_search_filters_by_tag_and_category(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "a", description="共同关键词", tags=("边界",))
    write_entry(store, "b", category="工具与环境", description="共同关键词")

    code, report = run(
        capsys, ["search", "共同", "--tag", "边界", "--store", str(store), "--json"], tmp_path
    )
    assert [item["name"] for item in report["results"]] == ["a"]

    code, report = run(
        capsys,
        ["search", "共同", "--category", "工具与环境", "--store", str(store), "--json"],
        tmp_path,
    )
    assert [item["name"] for item in report["results"]] == ["b"]


def test_search_result_carries_metadata(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "meta", description="描述", tags=("甲", "乙"), updated="2026-01-02")

    code, report = run(capsys, ["search", "描述", "--store", str(store), "--json"], tmp_path)

    item = report["results"][0]
    assert item["category"] == "协作方式"
    assert item["tags"] == ["甲", "乙"]
    assert item["updated"] == "2026-01-02"
    assert item["path"].endswith("entries/meta.md")


def test_list_and_category_filter(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "one")
    write_entry(store, "two", category="用户画像")

    code, report = run(capsys, ["list", "--store", str(store), "--json"], tmp_path)
    assert {item["name"] for item in report["results"]} == {"one", "two"}

    code, report = run(
        capsys, ["list", "--category", "用户画像", "--store", str(store), "--json"], tmp_path
    )
    assert [item["name"] for item in report["results"]] == ["two"]


def test_archive_moves_entry_and_reindexes(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "stale", description="过时条目")
    write_entry(store, "keep", description="保留条目")
    run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)

    code, _ = run(capsys, ["archive", "stale", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_OK
    assert not (store / "entries" / "stale.md").exists()
    assert (store / "archive" / "stale.md").is_file()
    directory = (store / "MEMORY.md").read_text(encoding="utf-8")
    assert "**协作方式**（1）" in directory
    index = (store / "index" / "协作方式.md").read_text(encoding="utf-8")
    assert "过时条目" not in index
    assert "保留条目" in index


def test_archive_unknown_entry_fails(tmp_path, capsys):
    store = make_store(tmp_path)

    code, _ = run(capsys, ["archive", "ghost", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_ERROR


def test_store_path_comes_from_local_rules(tmp_path, capsys):
    home = tmp_path / "home"
    (home / ".agents").mkdir(parents=True)
    home_store = home / "custom-store"
    (home_store / "entries").mkdir(parents=True)
    (home_store / "index").mkdir()
    (home_store / "config.json").write_text(
        json.dumps({"version": 1, "categories": CATEGORIES}, ensure_ascii=False),
        encoding="utf-8",
    )
    (home / ".agents" / "LOCAL.md").write_text(
        "<!-- memory:begin -->\n## 记忆库\n\n- 路径：`"
        + str(home_store)
        + "`\n<!-- memory:end -->\n",
        encoding="utf-8",
    )
    write_entry(home_store, "here")

    code, report = run(capsys, ["reindex", "--json"], home)

    assert code == mem.EXIT_OK
    assert report["store"] == str(home_store)
    assert (home_store / "MEMORY.md").is_file()


def test_missing_config_is_reported(tmp_path, capsys):
    home = tmp_path / "home"
    home.mkdir()

    code = mem.main(["reindex"], home=home)
    captured = capsys.readouterr()

    assert code == mem.EXIT_ERROR
    assert "错误" in captured.err


def test_human_output_for_each_command(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "one", description="描述一")
    write_entry(store, "gone", description="将被归档")

    code = mem.main(["reindex", "--store", str(store), "--json"], home=tmp_path)
    capsys.readouterr()
    assert code == mem.EXIT_OK

    code = mem.main(["reindex", "--store", str(store)], home=tmp_path)
    assert "协作方式: 2" in capsys.readouterr().out

    code = mem.main(["search", "描述", "--store", str(store)], home=tmp_path)
    assert "one" in capsys.readouterr().out

    code = mem.main(["list", "--store", str(store)], home=tmp_path)
    assert "gone" in capsys.readouterr().out

    code = mem.main(["verify", "--store", str(store)], home=tmp_path)
    assert "ok: true" in capsys.readouterr().out

    code = mem.main(["archive", "gone", "--store", str(store)], home=tmp_path)
    assert "已归档" in capsys.readouterr().out


def test_archive_existing_target_fails(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "dup")
    (store / "archive" / "dup.md").write_text("旧归档\n", encoding="utf-8")

    code = mem.main(["archive", "dup", "--store", str(store)], home=tmp_path)
    captured = capsys.readouterr()

    assert code == mem.EXIT_ERROR
    assert "已有同名条目" in captured.err


def test_remove_deletes_entries_and_reindexes(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "drop", description="要删的")
    write_entry(store, "stay", description="保留的")
    run(capsys, ["reindex", "--store", str(store), "--json"], tmp_path)

    code, report = run(capsys, ["remove", "drop", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_OK
    assert report["removed"] == ["drop"]
    assert not (store / "entries" / "drop.md").exists()
    index = (store / "index" / "协作方式.md").read_text(encoding="utf-8")
    assert "要删的" not in index
    assert "保留的" in index


def test_remove_reports_unknown_names(tmp_path, capsys):
    store = make_store(tmp_path)

    code, report = run(capsys, ["remove", "ghost", "--store", str(store), "--json"], tmp_path)

    assert code == mem.EXIT_ERROR
    assert report["missing"] == ["ghost"]


def test_search_human_output_includes_path(tmp_path, capsys):
    store = make_store(tmp_path)
    write_entry(store, "one", description="描述一")

    code = mem.main(["search", "描述", "--store", str(store)], home=tmp_path)
    out = capsys.readouterr().out

    assert code == mem.EXIT_OK
    assert "entries/one.md" in out
