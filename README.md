# philosophy-skills

个人 agent skill 仓库，通过 [`npx skills`](https://github.com/vercel-labs/skills) 安装到
Claude Code / Codex。当前包含 `setup-philosophy-agents`（把全局 AGENTS.md 安装到各 agent 的配置目录）、
`writing-docs`（技术文档的写作流程与模板）、`editing-docs`（改写已有文档）、`audit-flow`（审计流水线与报告规范）、
`audit-docs`（技术文档审计）、`comment-audit`（代码注释审计）、`ppt-slides`（做和改本地 .pptx 幻灯片）、
`log-audit`（代码日志审查）、`teach-me`（带用户学一个新知识）。

## 安装

```bash
npx skills add philosophy912/skills -g -a claude-code codex -y
```

`-g` 全局安装（装上仓库全部 skill），`-a` 指定 agent，`-y` 免确认。

装完后在 agent 里运行：

```text
/setup-philosophy-agents install
```

`~/.agents/AGENTS.md` 会被建好；Claude Code 与 Codex 各拿到一条指向它的链接。
DSH / DSH-TUI 原生读取 `~/.agents/AGENTS.md`，不需要额外链接。

## setup-philosophy-agents

这个技能的唯一作用是把仓库作者（philosophy）个人的全局工作规则装到各 agent 的配置目录——规则内容是作者自己的使用习惯，不装不影响本仓库其他任何技能的功能。如果这套习惯不合你的用，从安装命令里去掉 `-s 'setup-philosophy-agents'` 即可，其余 skill 照常安装使用。

| 命令 | 作用 |
|------|------|
| `install` | 创建链接/副本；冲突默认停下，`--force` 备份后接管 |
| `status` | 只读检查，全部就绪时退出码 0 |
| `sync` | 修复断链、刷新复制模式内容 |
| `uninstall` | 移除本工具创建的文件，恢复最近备份 |

通用参数：`--dry-run`、`--json`、`--copy`。

### 安装目标

| 目标 | 路径 |
|------|------|
| 枢纽 | `~/.agents/AGENTS.md` |
| Codex | `~/.codex/AGENTS.md` |
| Claude Code | `~/.claude/CLAUDE.md` |
| DSH / DSH-TUI | 原生读取 `~/.agents/AGENTS.md` |

### 本机专属规则

`AGENTS.md` 是所有人共用的全局规则；只属于这台机器的信息（私有 skill 包路径、凭据位置、本机脚本入口）写在 `~/.agents/LOCAL.md`。

- 安装时若该文件不存在，脚本会用 skill 内的空骨架模板创建一份；**已存在则不覆盖**。
- 全局规则里有一节指向它：存在则先读它再执行全局规则，冲突时以它为准。
- `status` 报告它的状态（`不存在` / `已创建未填写` / `已填写`）；`uninstall` 不删除它。

该文件不进仓库。放在 skill 目录里会随 `npx skills add` 的整目录覆盖而丢失，所以落在 `~/.agents/` 下。

### 平台

- macOS / Linux / WSL：默认软链。
- Windows：先尝试软链，失败自动降级为复制，用 `sync` 刷新内容。
- `--copy` 可在任何平台强制复制模式。

### 升级

重新执行安装命令，拉取本仓库 skill 的最新版本：

```bash
npx skills add philosophy912/skills -g -a claude-code codex -y
```

复制模式（Windows）需要再同步一次：

```bash
/setup-philosophy-agents sync
```

Unix 软链模式下，`npx skills update` 后无需额外操作。

## writing-docs

写给人读的技术文档：先拷问出问题清单，再定大纲，问答填内容，最后修剪成自足、大白话的一篇。自带一个技术文档模板。

## editing-docs

改已有文档：先拷问出这篇该回答哪些问题，再和用户确认文档要承担什么，按读者的任务重排整体结构，最后才改语言、还引用债、删到更短。和 `writing-docs` 的分工：新写走那边，改旧稿走这边。

## audit-docs

审计技术文档的三个维度：文档之间、文档与代码/配置之间是否冲突；目标读者能否读懂并做完他的事；
技术要求是否可实现。非技术文档跳过。只出报告不改文档。

## ppt-slides

做和改本地 .pptx 幻灯片。做新的：拷问提纲出页面清单，挑风格和字体小样，逐页写页面代码、
渲染成图给用户点头，交付的就是原生可编辑的 pptx。改已有的：没有草稿就直接改 pptx 的文字、图片、页序，
加页或改版式则重做那一页再插回去。

## log-audit

逐条审计代码日志：关键函数出入参、外部调用、错误路径是否留痕，级别、内容、性能是否得当。只出报告不改代码。

## teach-me

带用户学一个新知识：首次先了解用户的目的、基础与讲解偏好，再给整体框架和带状态的路线图并定下本次目标；
之后带路逐个讲——每个知识点先抛场景让用户猜、再讲清、再让用户复述或判断，答对才算懂；收尾请用户讲回来。
若连续追问暴露出前置知识缺口，先直答原问题、建议最小补学点并用日常类比浅讲，再回接原答案；按学生反馈动态调整讲法。
记录放 `~/.philosophy/learning/`（学习者档案 + 每个主题一份主题笔记），同一主题再学先开场回忆再续上，不重复问。

## 开发

```bash
# 全部测试（覆盖率门槛 90%）
python3 -m pytest

# 静态检查
ruff check skills/
ruff format skills/ --check
```

## 目录结构

```
skills/
├── setup-philosophy-agents/
│   ├── SKILL.md             # agent 入口
│   ├── agents/openai.yaml   # Codex 元数据
│   ├── AGENTS.md            # 全局指令源文件
│   ├── LOCAL.md             # 本机专属规则的空骨架模板
│   ├── scripts/
│   │   └── setup_agents.py
│   └── tests/
├── writing-docs/
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   └── references/
│       └── templates/       # 技术文档模板
├── editing-docs/
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   └── references/
│       └── rewrite-examples.md  # 四类路障的改稿示例
├── audit-docs/
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   └── references/
│       └── audit-rules.md   # 冲突、可理解、可实现三维度审查规则
├── ppt-slides/
│   ├── SKILL.md             # 两条入口：做新的 / 改已有的
│   ├── agents/openai.yaml
│   ├── package.json         # pptxgenjs
│   ├── references/          # craft、build-slides、edit-pptx、design-seeds
│   ├── scripts/             # build_deck、字体候选、渲染、pptx_edit.py
│   ├── templates/           # theme.mjs、layouts.mjs 的起始版本
│   └── tests/
├── log-audit/
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   └── references/
│       └── audit-rules.md   # 日志审查规则
└── teach-me/
    ├── SKILL.md
    └── agents/openai.yaml
```

## 许可证

MIT，详见 [LICENSE](LICENSE)。
