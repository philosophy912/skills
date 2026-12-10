---
name: setup-philosophy-agents
description: 安装并同步全局 AGENTS.md 到 Claude Code、Codex、DSH / DSH-TUI；支持状态检查与卸载恢复。
disable-model-invocation: true
---

# setup-philosophy-agents

把本 skill 包内的 `AGENTS.md` 安装为所有 agent 的全局指令文件。

| 目标 | 路径 |
|------|------|
| 总入口 | `~/.agents/AGENTS.md` |
| Codex | `~/.codex/AGENTS.md` |
| Claude Code | `~/.claude/CLAUDE.md` |
| DSH / DSH-TUI | 原生读取 `~/.agents/AGENTS.md`，无需额外链接 |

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

- `install`：创建链接/副本；冲突时退出码 2（处理见「冲突处理」）。
- `status`：只读检查，退出码 0 表示全部就绪。
- `sync`：修复失效链接、刷新复制模式内容；冲突处理同上。
- `uninstall`：移除本工具创建的文件，恢复最近一次备份。
- 通用参数：`--dry-run`、`--json`、`--copy`。

## 冲突处理

`install` 或 `sync` 返回冲突（退出码 2）时：

1. 把 `--json` 输出里的冲突路径列给用户看；
2. 说明 `--force` 会先备份再接管；
3. 得到用户明确同意后，再加 `--force` 重跑。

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

`agent-memory` 技能尚未成熟，本 skill 暂不安装记忆库：

- `install` / `sync` / `uninstall` 只处理全局规则文件与 `LOCAL.md`，不初始化、不导入、不卸载记忆库。
- 不要运行 `scripts/setup_memory.py`，也不要向用户询问记忆库的位置、入口、分类词表或旧记忆导入。
- `scripts/setup_memory.py` 及其测试保留在仓库里但处于停用状态；`AGENTS.md` 的「记忆」一节也已整节移除。等 `agent-memory` 成熟后，再从 git 历史一并恢复。

## 平台

- macOS / Linux / WSL：默认软链。
- Windows：先尝试软链，失败自动降级为复制；`sync` 负责刷新复制内容。
- `--copy` 可在任何平台强制复制模式。

## 依赖

Python ≥ 3.10，仅标准库。
