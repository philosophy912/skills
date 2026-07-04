# CLAUDE.md

本文件是给 AI agent（Claude Code / Codex / OpenCode）的项目协作指南。开始工作前先读完。

## 项目是什么

`philosophy-skills` 是一套跨 **Claude Code / Codex / OpenCode** 的个人 skill 能力包，通过
[`npx skills`](https://github.com/vercel-labs/skills) 安装到各 agent 的 skills 目录。

- 每个 skill 自包含：`SKILL.md` + `scripts/` + 可选 `references/` + `tests/`
- 配置统一存放在 `~/.sophia/`，通用部分进 `common.json`，技能特有进 `<skill-name>.json`
- 安装/结构规范见 [README](README.md)，配置规范见 [docs/spec/config-spec.md](docs/spec/config-spec.md)

## 安装方式（用户侧，非开发）

```bash
npx skills add philosophy912/skills -y -g --agent claude-code codex opencode
```

本仓库只支持这三个 agent（`--agent` 显式限定）。开发时不需要安装，直接在仓库内改 `skills/` 即可。

## 仓库结构

```
skills/
├── cat-video-analyzer/    # 猫咪监控视频分析（离线批处理）
└── wikipedia_restapi/     # Wikipedia REST API 查询
docs/
├── spec/                  # 技术文档（配置规范 / 写 skill / 测试指南 / 依赖策略）
├── reference/             # 参考资料（跨平台环境）
└── issue/                 # 缺陷文档（修复缺陷必写：问题 / 根因 / 方案 / 验证）
temp/                      # 临时草稿（git 忽略，不提交）
```

## 配置目录规范

所有 skill 的配置统一存放在 `~/.sophia/`（跨平台用 `Path.home() / ".sophia"`，Windows 即
`%USERPROFILE%\.sophia\`）：

| 文件 | 用途 |
|------|------|
| `~/.sophia/common.json` | 跨技能通用配置（如 `timezone`） |
| `~/.sophia/<skill-name>.json` | 该技能特有配置（文件名与技能名一一对应） |

**硬性规则：**

1. **配置文件名 = 技能名**。`cat-video-analyzer` → `cat-video-analyzer.json`，不得自定义。
2. **通用字段进 `common.json`，特有字段进 `<skill>.json`**。判断标准：该字段是否被 ≥2 个技能共用。
   只有一个技能用的字段不进 `common.json`。
3. **运行时数据路径（state / raw 等）在技能配置里显式指定，不自动推断默认目录**。
   如 `cat-video-analyzer.json` 里的 `data.state_path` / `data.raw_dir`，必填，不配则该技能不执行。
4. **配置格式统一 JSON**（不用 TOML）。`~/.sophia/` 不进任何仓库。
5. 详见 [docs/spec/config-spec.md](docs/spec/config-spec.md)。

## 跨平台要求

- **Python ≥ 3.10**（`pyproject.toml` 的 ruff `target-version = py310`）。
- 所有 skill 必须同时支持 **macOS / Linux / Windows**（Windows 含 `cmd` 与 `PowerShell`）。
- 路径走 `pathlib`，不硬编码挂载点 / 分隔符；用户目录用 `Path.home()`。
- 子进程用 `subprocess.run(..., creationflags=...)`（Windows 避免弹窗），禁 `shell=True`。
- 文件 IO 显式 `encoding="utf-8"`。
- 详见 [docs/reference/environment.md](docs/reference/environment.md)。

## 依赖策略

1. **标准库优先**，尽量不引入第三方包。
2. 可选依赖（如 `Pillow`）用 `try/except ImportError` 软降级，缺失时给安装提示，不裸抛
   `ModuleNotFoundError`。
3. 第三方依赖在该 skill 的 `scripts/requirements.txt` 声明。
4. **不擅自 `pip install`**——只提示，让用户/agent 装。
5. 详见 [docs/spec/dependencies.md](docs/spec/dependencies.md)。

## 文档约定

| 位置 | 用途 |
|------|------|
| `SKILL.md` | agent 运行时入口，描述触发条件、调用约定、工作流 |
| `references/` | agent 运行时按需读的细节文档（协议、规则、格式） |
| `docs/spec/` | 仓库级技术规范（开发者读，agent 运行时不读） |
| `docs/issue/` | 缺陷修复记录 |

## ⚠️ 测试是硬性要求

**每个 skill 脚本的单元测试行覆盖率必须 ≥ 90%。** 这不是建议，是准入门槛。

- 新增脚本 → 必须同时写测试到 90%+
- 修改脚本 → 必须跑测试确认未掉覆盖率，新增分支补对应用例
- 提交前在仓库根跑 `python3 -m pytest`，`fail_under = 90` 会卡住不达标的合并

测试怎么写、怎么跑，见 [docs/spec/testing-guide.md](docs/spec/testing-guide.md)。

## 修复缺陷的文档要求

修复任何**缺陷（bug）**时，**必须**在 `docs/issue/` 下新建一个 md 文档（文件名
`issue-<日期>-<简述>.md`），至少包含：问题描述、根本原因、解决方案、验证。模板见
[docs/issue/TEMPLATE.md](docs/issue/TEMPLATE.md)。纯新增功能、文档、重构类改动不需要写 issue 文档。

## 常用命令

```bash
# 跑全部测试（CI 等价）
python3 -m pytest

# 单 skill 测试 + 覆盖率
cd skills/<skill-name>
python3 -m pytest --cov=scripts --cov-report=term-missing -q

# Ruff 静态检查（提交前必过）
ruff check skills/
ruff format skills/ --check
```
