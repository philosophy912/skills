# AGENTS.md

本文件是本仓库的开发指南，给 AI agent 读。

## 项目是什么

`philosophy-skills` 是个人 skill 仓库，通过 `npx skills` 安装到 Claude Code / Codex。
本仓库当前包含 `setup-philosophy-agents`：把全局 AGENTS.md 安装到各 agent 的配置目录。

全局 AGENTS.md 的源文件是 `skills/setup-philosophy-agents/AGENTS.md`。不要直接修改安装产物
（`~/.agents/AGENTS.md`、`~/.codex/AGENTS.md`、`~/.claude/CLAUDE.md`）。

## 仓库结构

```
skills/setup-philosophy-agents/
├── SKILL.md             # agent 入口（user-invoked）
├── agents/openai.yaml   # Codex 元数据
├── AGENTS.md            # 全局指令源文件
├── scripts/             # setup_agents.py
└── tests/               # pytest 用例
```

## 硬性规则

- **测试覆盖率 ≥ 90%**：修改 `scripts/` 必须补测试，提交前跑 `python3 -m pytest`。
- **Ruff 必过**：`ruff check skills/` 与 `ruff format skills/ --check`。
- **跨平台**：macOS / Linux / WSL / Windows；路径用 `pathlib`，子进程禁用 `shell=True`，
  Windows 软链失败必须降级为复制。
- **只用标准库**：安装器不引入第三方运行时依赖。
- **临时产出写 `temp/`**：不提交。

## 常用命令

```bash
cd skills/setup-philosophy-agents
python3 scripts/setup_agents.py status
python3 scripts/setup_agents.py install --dry-run
python3 scripts/setup_agents.py install
python3 scripts/setup_agents.py sync
python3 scripts/setup_agents.py uninstall --dry-run
```

## 修改 AGENTS.md 后

1. 编辑 `skills/setup-philosophy-agents/AGENTS.md`。
2. Unix 软链模式无需操作；复制模式执行 `sync`。
3. 跑测试确认未破坏安装逻辑。

## Agent skills

### Issue tracker

本仓库 issue 用 GitHub Issues 跟踪，经 `gh` CLI 操作。详见 `docs/agents/issue-tracker.md`。

### Triage labels

使用五个默认 triage 标签（标签名即角色名）。详见 `docs/agents/triage-labels.md`。

### Domain docs

single-context 布局：根目录 `GLOSSARY.md` + `docs/adr/`。读取规则见 `docs/agents/domain.md`。
