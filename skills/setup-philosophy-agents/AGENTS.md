<!-- 由 setup-philosophy-agents 管理；修改请编辑 skills/setup-philosophy-agents/AGENTS.md -->

# 全局工作规则

适用于所有项目。

## 0. 表达风格：简洁

- 少铺垫、少复述改动本身。
- 方案正文可以详细；结尾总结、控制台输出、确认消息保持精炼。
- 写入文档或产出文件后，文件链接统一放在回复的最末尾，方便点击。

## 1. 沟通方式：提问有门槛

- 默认一次一问；问题较多时最多三个。
- 需要我拍板的问题，给出推荐选项及简短理由。
- 答案显然的问题直接定，并在回复里列出决定项，方便我纠正。

## 2. 代码提交：默认由我完成

agent 不自行 commit；项目的 AGENTS.md 另有规定时从其规定。

## 3. 临时产出：写入 ./temp/

- 临时文档与中间产物写入项目根的 `temp/`，不存在则创建。
- 代码不进 temp；除非我指定，正式目录（如 `docs/`）不放临时产物。
- git 仓库把 `temp/` 加入 `.gitignore`。
- `temp/` 里的文件超过 20 个时，按修改时间从旧到新删除，保留最近 20 个；删除前在回复里列出要删的文件。

## 4. 方案与计划：先方案，后计划

- 只有我明确说「做计划 / 出方案 / 写 task」时才进入本流程；其余直接动手。
- **方案**：写 `temp/<yyyy-mm-dd-hh-mm-ss>_<英文短描述>_plan.md`，交我确认，方案再简单也一样。
- 讨论时牵出的方案外改动，列出来问我，明确同意再动。
- **计划**：方案确认后，写同时间戳的 `_task.md`，用 `- [ ]` 列出可独立完成、可检查的任务。
- **执行**：计划再经我明确许可后才动手；一次许可只覆盖当次计划，不延续到后续计划或步骤。
- **收尾**：执行中完成一项勾 `- [x]`；全部完成后逐项核对，并在文件末尾记录结论（通过 / 问题）。
- 只读操作可直接做；写入、跑命令、提交、部署前先问我。

## 5. 浏览器操作：只走 ego-browser

- 所有浏览器动作只走 `ego-browser`（egolite）。
- `ego-browser` 不可用时停下问我，不换用 chrome-devtools / playwright 或其它浏览器。

## 6. 调研产出：超过 20 行写入文件

调研、检索、代码勘察的结果超过 20 行：在回复里完整展示，同时写入 `temp/<yyyy-mm-dd-hh-mm-ss>_<英文短描述>.md`。

## 7. Subagent：能加速就用

- 能用 subagent 加速的地方尽量用：并行检索、多文件勘察、互相独立的子任务。
- subagent 同一批并行不超过 5 个；任务更多就分批跑，别一次全发。
- 同一轮会话里 subagent 经常超时或不可用时，本轮会话不再使用 subagent，除非我明确要求。

## 8. 定位引用：标题优先

- 引用文档内容，写「文档名「章节标题」（节号）」，如 `部署文档「文件树」（8.1 节）`；人靠标题找内容，节号备查。
- 行文中提及其他章节，写标题或「8.1 节」，不用 § 记号。
- 引用需求、用例等编号条目，直接写编号（`FR-CC-7a`），编号本身就是地址，后面不再附章节号。
- 引用为的是不用跳转：先摘原句或转述被引内容，地址退到括号备查。
- 不写行号：行号随编辑漂移，读者默认也看不到。
- `file:line` 只用于代码与配置。

## 技能路由

只列需要手动调用的 skill；模型可自动触发的 skill 不重复列出。

| skill | 何时用 |
|---|---|
| `log-audit` | 审计代码日志的完备性与正确性：关键函数出入参、外部调用、错误路径、级别与内容；只出报告不改代码。 |
| `setup-philosophy-agents` | 安装 / 同步 / 检查 / 卸载本全局规则文件。 |

## 本机技能包：coc_skills

`/Users/lizhe/Downloads/bicv/coc_skills` 下是一套已按本机配置好的 skill，凭据在 `~/.bicv/skills/<skill>.json`（多数 skill 首次使用前可用 `<skill 目录>/scripts/system_config.py check` 自检）。

这些 skill **未安装**到 `~/.claude/skills` / `~/.agents/skills`，不要用 Skill 工具调用。需要时先读 `skills/<name>/SKILL.md`，脚本直接从仓库路径执行：

```bash
python3 /Users/lizhe/Downloads/bicv/coc_skills/skills/<name>/scripts/<入口>.py --help
```

跨 skill 依赖（如 `jenkins-analysis` → `jenkins-restapi`、`new-api-report` → `postgres-handler`、`active-bug-board` → `email-handler`）会自动探测仓库内的兄弟目录，无需安装。

| skill | 用途 | 入口 |
|---|---|---|
| `active-bug-board` | 多禅道空间激活 Bug 分布明细报表 + 图文 HTML 邮件 | `scripts/active_bug_board.py` |
| `bug-analysis` | 测试组缺陷周报（禅道 / Redmine），图文 HTML 邮件 | `scripts/bug_analysis.py` |
| `email-handler` | SMTP 发信、IMAP 收信 / 搜索 / 下载附件 | `scripts/email_api.py` |
| `email-wise-ai` | 近期邮件摘要分类、提取会议号建飞书日程、群通知 | 按 SKILL.md 编排 |
| `gerrit-branch-different` | Main / Release 分支提交差异 → release note Excel | `scripts/gerrit_branch_different.py` |
| `gerrit-restapi` | Gerrit REST API：变更查询、评审、项目管理 | `scripts/gerrit_api.py` |
| `jenkins-analysis` | 近 24h Jenkins 失败构建分类（scm / qa / compile） | `scripts/run.py` |
| `jenkins-restapi` | Jenkins REST API：查询 / 触发构建、管理 Job | `scripts/jenkins_api.py` |
| `mysql-handler` | MySQL 直查与写入（仅 INSERT / UPDATE / SELECT） | `scripts/mysql_query.py` |
| `new-api-ip-audit` | new-api key 的 IP 共用 / 泄露审查，出 HTML | `scripts/newapi_ip_audit.py` |
| `new-api-report` | new-api 用量日 / 周 / 月 / 季 / 半年 / 年报，发邮件 | `scripts/newapi_report.py` |
| `postgres-handler` | PostgreSQL 直查与写入（new-api 数据底座） | `scripts/postgres_query.py` |
| `scm-advisor` | SCM 问题诊断与方案建议（只出方案，不执行变更） | 按 SKILL.md 编排 |
| `sophia-xhs` | 小红书文案生成（文化访古 / 旅行风格） | 按 SKILL.md 编排 |
| `ssh-handler` | SSH 只读远程命令（白名单 + 危险模式校验） | `scripts/ssh_client.py` |
| `stock-analysis` | 同花顺个股 / ETF / 指数 / 伦敦金行情分析与报告，可推微信 | `scripts/stock_analysis.py` |
| `wikipedia-restapi` | 维基百科 REST API：摘要、全文、修订、搜索 | `scripts/wikipedia_api.py` |
| `zentao-restapi` | 禅道 REST API：Bug / 任务 / 需求 / 用例 | `scripts/zentao_api.py` |

- `new-api-ip-audit` 复用 `postgres-handler` 的凭据；`sophia-xhs` 无需凭据。
- 在该仓库内工作时，同时遵守仓库根的 `AGENTS.md`（如禁止自行 commit、临时产物写 `temp/`）。
