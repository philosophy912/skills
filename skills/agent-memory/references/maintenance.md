# 整理与审核

用户说「整理记忆」时按下面的顺序走。每一步都要有可检查的结果，不能只做一半。

## 1. 校验

```bash
python3 scripts/mem.py verify
```

- `ok: true`：直接进入下一步。
- 出现 `条目未被任何分类索引收录`：跑一次 `reindex`，再 `verify`。
- 出现 `分类不在词表里`：把条目的 `category` 改成词表里的分类，或与用户确认后补进 `config.json`。
- 出现 `缺少 frontmatter` / `缺少字段`：补齐字段；补不齐就问用户这条是否还值得留。
- 出现 `索引行指向不存在的条目`：说明有人手工删了条目文件，重跑 `reindex` 清掉悬空行。

## 2. 合并同主题

- 判据：两条的 `description` 讲的是同一件事，只是换了说法。
- 做法：保留一条的文件名，把另一条独有的内容并进去，`updated` 刷新到今天，删除被合并的那个文件。
- 合并后跑 `reindex`，确认分类计数少了一条。

## 3. 归档过时条目

```bash
python3 scripts/mem.py archive <name>
```

- 什么时候归档：结论已经被新结论取代、只对某个已废弃项目成立、用户明确说「这条不要了」。
- 归档只移动不删除，随时可以捞回。
- 「协作方式」类条目默认不归档，除非用户点名——纠正类信息最贵。

## 4. 收尾

```bash
python3 scripts/mem.py reindex
python3 scripts/mem.py verify
```

向用户报告：合并了几条、归档了哪几条、还剩多少条。`verify` 不返回 `ok: true` 就不算完成。

## 迁移审核清单

一次性导入旧记忆后，记忆库根目录会出现 `REVIEW.md`，形如：

```markdown
1. `entries/edit-scope.md` ← `~/.claude/projects/<slug>/memory/feedback_edit_scope.md`
   分类：协作方式 · 摘要：引用文件≠授权修改
2. ...
```

用户回复编号（例如「删 3、7」）后，按编号在清单里查出条目名，执行 `mem.py remove <name> [<name> ...]`——它会删文件并重建索引；确认无误后移除 `REVIEW.md`。
