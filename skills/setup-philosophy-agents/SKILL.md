---
name: setup-philosophy-agents
description: 安装并同步全局 AGENTS.md 到 Claude Code、Codex、Antigravity、Grok、Pi、opencode、DSH / DSH-TUI；支持状态检查与卸载恢复。
disable-model-invocation: true
---

# setup-philosophy-agents

把本 skill 包内的 `AGENTS.md` 安装为所有 agent 的全局指令文件。

| 目标 | 路径 |
|------|------|
| 总入口 | `~/.agents/AGENTS.md` |
| Codex | `~/.codex/AGENTS.md` |
| Claude Code | `~/.claude/CLAUDE.md` |
| Antigravity (agy) | `~/.gemini/config/AGENTS.md` |
| Grok | `~/.grok/AGENTS.md` |
| Pi | `<agent-dir>/AGENTS.md`，默认 `~/.pi/agent/`；`PI_CODING_AGENT_DIR` 为相对路径时拼到 home 下，绝对路径忽略 |
| opencode | `~/.config/opencode/AGENTS.md` |
| DSH / DSH-TUI | 原生读取 `~/.agents/AGENTS.md`，无需额外链接 |

未覆盖：qwen-code（`QWEN.md`）、Cursor（`.cursor/rules`）不读 AGENTS.md 约定，本机未安装，暂不支持。

## 何时使用

- 首次安装，或换机器后需要铺开全局规则
- 修改 `AGENTS.md` 后需要同步到复制模式的目标（Windows）
- 链接失效、文件被覆盖、需要检查安装状态
- 需要卸载并恢复旧配置
- 需要填写本机专属规则（`LOCAL.md`）

## 命令

在 skill 目录下执行：

```bash
python3 scripts/setup_agents.py status
python3 scripts/setup_agents.py install
python3 scripts/setup_agents.py sync
python3 scripts/setup_agents.py uninstall
```

- `install`：创建链接/副本；遇到非本工具管理的文件时自动备份接管，默认一次跑通。
- `status`：只读检查，退出码 0 表示全部就绪。
- `sync`：修复失效链接、刷新复制内容；冲突处理同 `install`。
- `uninstall`：移除本工具创建的文件，恢复最近一次备份。

## 冲突处理

`install` / `sync` 遇到「目标已存在且非本工具管理」的文件时不再拦截：

1. 先把原文件备份为 `<原路径>.bak.<时间戳>`（同名冲突自动加序号）；
2. 然后接管：创建链接，平台不支持时降级为复制；
3. 输出里逐条列出被接管的路径、原文件概况（大小/行数）与备份路径，事后能对上动了什么；
4. 退出码 0，一次跑通，无需二次确认。

例外：目标路径是**目录**时无法备份接管，报 `blocked` 并以退出码 1 结束，需人工移开目录后重跑。

`--force` 参数保留但已废弃（传入无效果），仅为兼容旧脚本不报错。

## 本机专属规则（LOCAL.md）

全局规则是所有人共用的；本机专属规则写在 `~/.agents/LOCAL.md`，与 `~/.agents/AGENTS.md` 同目录，不进仓库。

- **落点**：`~/.agents/LOCAL.md`。不能放 skill 目录内 —— `npx skills add` 会先删掉整个 skill 目录再重新拷贝，放在那里的内容每次升级都会丢。
- **模板**：skill 目录内的 `LOCAL.md` 是空骨架，随仓库分发。`install` / `sync` 时若目标不存在就用模板创建一份；**已存在则一律不覆盖**，用户写的内容优先。
- **状态**：`status` 会报告 `不存在` / `已创建未填写` / `已填写`。
- **卸载**：`uninstall` 不删除这个文件，它是用户内容，只在输出里提示位置。

### 安装后引导用户填写

`install` 或 `sync` 跑完后，看输出里 `local` 一项：

- 状态是 `已创建未填写`（或文件不存在）→ **主动问用户**：这台机器上有哪些全局规则里没有的本机信息？给出几个常见项提示方向 —— 私有 skill 包路径、凭据位置、本机脚本入口。拿到回答后写进 `~/.agents/LOCAL.md`。
- 状态是 `已填写` → 不要重复询问，只在用户问起时展示内容。

只写本机环境信息，不写行为偏好（表达风格、提问方式这类留在全局规则里）。用户可以只写一行指针指向别处，不必把细则全搬进来。

写入前把要写的内容给用户过目，征得同意后再落盘。

## 记忆库（暂不启用）

记忆库暂不可用：`install` / `sync` / `uninstall` 只处理全局规则文件与 `LOCAL.md`。用户问起时告知暂不可用即可；`scripts/setup_memory.py` 保留在仓库里备用，等 `agent-memory` 成熟后再启用。

## 平台

- macOS / Linux / WSL：默认软链。
- Windows：先尝试软链，失败自动降级为复制；`sync` 负责刷新复制内容。
- `--copy` 可在任何平台强制复制模式。

## 依赖

Python ≥ 3.10，仅标准库。
