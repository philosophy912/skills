# Issue tracker：GitHub

本仓库的 issues 与 specs 以 GitHub issues 形式存放，所有操作经 `gh` CLI 完成。

## 约定

- **创建 issue**：`gh issue create --title "..." --body "..."`，多行 body 用 heredoc。
- **读取 issue**：`gh issue view <number> --json number,title,body,labels,comments`。
- **列出 issues**：`gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'`，按需加 `--label`、`--state` 过滤。
- **把 issue 挂为父 issue 的子项**：创建时 `gh issue create --parent <parent> ...`，或事后 `gh issue edit <parent> --add-sub-issue <child>`（`gh` 2.94+）。旧版 `gh`：`gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>`（database id，获取方式见 **Blocking**）。sub-issue 不可用时，在子 issue body 顶部写 `Part of #<parent>`。
- **阻塞（Blocking）**：用 GitHub **原生 issue 依赖**，这是规范且 UI 可见的表示。加边：`gh issue create --blocked-by <n>,<n> ...` 或 `gh issue edit <child> --add-blocked-by <blocker>`（`gh` 2.94+）。旧版 `gh`：`gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`，其中 `<blocker-db-id>` 是 blocker 的数字 **database id**（`gh api repos/<owner>/<repo>/issues/<n> --jq .id`，不是 `#number` 或 `node_id`）。依赖功能不可用时，降级为在子 issue body 顶部写 `Blocked by: #<n>, #<n>`。所有 blocker 关闭后，ticket 视为解除阻塞。
- **统计未解决的 blocker**：`gh api repos/<owner>/<repo>/issues/<n> --jq .issue_dependencies_summary.blocked_by`（只算 open blocker；0 表示可以开工）。`gh issue view <n> --json blockedBy` 也会列出已关闭的 blocker，需要过滤：`--jq '[.blockedBy.nodes[] | select(.state == "OPEN")] | length'`。
- **评论 issue**：`gh issue comment <number> --body "..."`
- **加 / 移除标签**：`gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **关闭**：先用 `gh issue comment <number> --body "..."` 写明原因，再 `gh issue close <number>`。对已关闭的 issue 执行 `gh issue close --comment` 会丢弃评论但仍返回 0。

仓库从 `git remote -v` 推断；在 clone 内运行时 `gh` 会自动识别。

只向用户自己的仓库提 issue。绝不提到 `mattpocock/skills`（这些 skill 的来源仓库），除非用户拥有它。在 fork 里 `gh` 可能默认指向上游仓库，所以每次会话第一次 `gh issue create` 前，先用 `gh repo view --json nameWithOwner` 核对目标仓库；不是用户的仓库就先和用户确认。

## PR 作为 triage 入口

**PRs as a request surface: no.** _（本仓库若把外部 PR 当作 feature request 处理，改为 `yes`；`/triage` 会读这个开关。）_

设为 `yes` 时，PR 走与 issue 相同的标签和状态，用对应的 `gh pr` 命令：

- **读取 PR**：`gh pr view <number>`，然后 `gh pr view <number> --comments`（非 TTY 时 `--comments` 只打印评论，不含 body），diff 用 `gh pr diff <number>`。
- **列出待 triage 的外部 PR**：`gh api --paginate 'repos/{owner}/{repo}/pulls?state=open' --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`。
- **评论 / 标签 / 关闭**：`gh pr comment`、`gh pr edit --add-label`/`--remove-label`、`gh pr close`。

GitHub 的 issue 和 PR 共用一个编号空间，裸 `#42` 可能是两者之一：先 `gh pr view 42`，失败再 `gh issue view 42`。

## 当 skill 说「发布到 issue tracker」

创建一个 GitHub issue。

## 当 skill 说「取相关 ticket」

按上文 **读取 issue** 的方式读。

## Wayfinding 操作

供 `/wayfinder` 使用。**map** 是单个 issue，**子** issue 作为 ticket。

- **Map**：单个带 `wayfinder:map` 标签的 issue，body 持有 Notes / Decisions-so-far / Fog。`gh issue create --label wayfinder:map`。
- **子 ticket**：以 GitHub sub-issue 形式挂到 map 上（见 **把 issue 挂为父 issue 的子项**）。sub-issue 不可用时，把子项加进 map body 的任务列表，并在子 issue body 顶部写 `Part of #<map>`。标签：`wayfinder:<type>`（`research`/`prototype`/`grilling`/`task`）。被认领后，ticket 指派给主导的 dev。
- **阻塞**：见 **约定** 下的 **Blocking**。
- **Frontier 查询**：列出 map 的 open 子项（`gh issue list --state open`，限定 map 的 sub-issue / 任务列表），去掉有未解决 blocker（见 **统计未解决的 blocker**，或 `Blocked by` 行里有 open issue）或已被指派的；按 map 顺序取第一个。
- **认领**：`gh issue edit <n> --add-assignee @me`，这是会话的第一次写操作。
- **解决**：`gh issue comment <n> --body "<answer>"`，然后 `gh issue close <n>`，再把上下文指针（gist + 链接）追加到 map 的 Decisions-so-far。
