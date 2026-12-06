---
name: setup-philosophy-agents
description: 安装并同步全局 AGENTS.md 与跨 agent 记忆库到 Claude Code、Codex、DSH / DSH-TUI；支持状态检查与卸载恢复。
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
- 首次安装或调整记忆库：位置、可见入口、分类词表、是否导入旧记忆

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

## 记忆库

`agent-memory` 技能用的全局记忆库由 `scripts/setup_memory.py` 初始化。这一步是可选的：只装全局规则、不初始化记忆库的旧流程照常可用。

### 引导安装

1. **探查**，先看清现状：
   - `python3 scripts/setup_agents.py status --json`
   - `python3 scripts/setup_memory.py status --json`
   - 读 `~/.agents/LOCAL.md`，看是否已登记记忆库路径。
2. **问四个决定**，每个都带推荐项：
   - 记忆库位置：默认 `~/.philosophy/agent-memory/`
   - 可见入口：默认建 `~/agent-memory`（软链；Windows 上失败改用目录联结）
   - 分类词表：默认六类——用户画像 / 协作方式 / 工具与环境 / 领域知识 / 决策记录 / 其他
   - 是否导入 Claude Code 现有记忆：是 / 否 / 先 dry-run 看清单
3. **展示草稿**：将要创建的文件、路径、分类词表、可见入口，等用户确认后再写盘。
4. **执行**：

   ```bash
   python3 scripts/setup_agents.py install
   python3 scripts/setup_memory.py install [--path DIR] [--no-link] [--categories ...]
   ```

   选了导入旧记忆时，先 `python3 scripts/setup_memory.py import-claude --dry-run` 出清单，确认后再跑一次去掉 `--dry-run`；导入完成后到 `agent-memory` 技能目录跑 `python3 scripts/mem.py reindex`，让分类目录与分类索引跟上。
5. **收尾**：报告记忆库位置、可见入口状态、导入条数；导入过的话给出 `REVIEW.md` 的路径，提醒用户按编号审核（按编号查出条目名后，用 `agent-memory` 技能的 `mem.py remove <name>` 删除）。

### 命令

```bash
python3 scripts/setup_memory.py status
python3 scripts/setup_memory.py install --dry-run
python3 scripts/setup_memory.py install
python3 scripts/setup_memory.py sync
python3 scripts/setup_memory.py import-claude --dry-run
python3 scripts/setup_memory.py uninstall
```

- `install`：建骨架、把路径登记进 `LOCAL.md` 的标记段、建可见入口。已存在的文件一律不覆盖；`--force` 先备份再重写。显式传 `--categories` 时会更新已有 `config.json`（先备份），随后需在 `agent-memory` 技能目录跑一次 `mem.py reindex`。
- `sync`：只补齐缺失的骨架文件、刷新路径登记，不重写已有内容；自定义的分类词表会被保留。
- `status`：只读检查，`ok: true` 表示骨架、路径登记、可见入口三项都就绪。
- `import-claude`：迁移旧记忆，`project` 类条目不迁；命中凭据关键词的条目跳过并单独列出；落盘后生成编号审核清单。
- `uninstall`：移除可见入口与路径登记，默认保留数据；`--purge --yes` 才删库。

### 冲突

`install` 返回退出码 2 时，可见入口的位置上已经有别的文件。把 `--json` 输出里的 `link` 给用户看，说明 `--force` 会先备份再接管，得到明确同意后才重跑。

### 软链

可见入口优先建软链；Windows 上软链失败改用目录联结（`mklink /J`，不需要管理员权限）；两者都不成才跳过并报告。**不复制**——复制的是活数据，会与真实记忆库分叉。

## 平台

- macOS / Linux / WSL：默认软链。
- Windows：先尝试软链，失败自动降级为复制；`sync` 负责刷新复制内容。
- `--copy` 可在任何平台强制复制模式。

## 依赖

Python ≥ 3.10，仅标准库。
