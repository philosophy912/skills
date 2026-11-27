---
name: setup-philosophy-agents
description: 安装并同步全局 AGENTS.md 到 Claude Code、Codex、DSH / DSH-TUI。首次接管全局指令文件、修复失效链接、Windows 复制模式同步、卸载恢复时使用。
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

## 平台

- macOS / Linux / WSL：默认软链。
- Windows：先尝试软链，失败自动降级为复制；`sync` 负责刷新复制内容。
- `--copy` 可在任何平台强制复制模式。

## 依赖

Python ≥ 3.10，仅标准库。
