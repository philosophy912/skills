# 如何新增 skill

## 目录结构

每个 skill 自包含，放在 `skills/<skill-name>/` 下：

```
skills/<skill-name>/
├── SKILL.md                  # agent 运行时入口（必需）
├── conftest.py               # pytest 路径配置（把 scripts/ 加入 sys.path）
├── scripts/                  # 脚本（必需，全 Python）
│   ├── requirements.txt      # 第三方依赖声明（有第三方依赖时必需）
│   └── *.py
├── tests/                    # 单元测试（必需）
│   └── test_*.py
└── references/               # agent 按需读的细节文档（可选）
    └── *.md
```

## SKILL.md

agent 运行时入口。必须包含：

- **frontmatter**：`name`（技能名，与目录名、配置文件名一致）+ `description`（触发条件描述，
  让 agent 知道何时调用本 skill）
- **调用约定**：通过 `python3 scripts/<entry>.py` 调用（相对 skill 目录），不依赖
  `${CLAUDE_PLUGIN_ROOT}` 等 agent 专有变量——`npx skills` 装到各 agent 后路径不同，
  用相对路径让 skill 跨 agent 通用
- **命令速查**：子命令 / 参数表
- **何时触发**：适用 / 不适用场景

## conftest.py

把 `scripts/` 加入 `sys.path`，让测试能 `import` 脚本模块：

```python
import sys
from pathlib import Path

_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_root / "scripts"))
```

## 配置

按 [config-spec.md](config-spec.md) 规范，配置文件放 `~/.sophia/<skill-name>.json`。
通用字段进 `~/.sophia/common.json`。运行时数据路径在技能配置里显式指定（必填）。

## 依赖

- 标准库优先，尽量不引入第三方包。
- 必须的第三方依赖写入 `scripts/requirements.txt`，脚本里 `try/except ImportError` 友好提示。
- 详见 [dependencies.md](dependencies.md)。

## 测试

- 每个 skill 必须有 `tests/` 目录，覆盖率 ≥ 90%。
- 全部 mock，绝不连真实服务 / 真实文件系统（用 `tmp_path` fixture）。
- 详见 [testing-guide.md](testing-guide.md)。

## 安装方式

本仓库通过 `npx skills` 安装：

```bash
npx skills add philosophy912/skills -y -g --agent claude-code codex opencode
```

新增 skill 后无需改安装命令——`npx skills` 会扫描 `skills/` 下所有子目录。
