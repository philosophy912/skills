# philosophy-skills

一个跨 **Claude Code / Codex / OpenCode** 的个人 skill 能力包，通过
[`npx skills`](https://github.com/vercel-labs/skills) 安装到各 agent。

| Skill | 作用 |
|-------|------|
| **cat-video-analyzer** | 离线批处理小米摄像头录到 NAS 的猫咪监控视频，识别狸花猫 / 黑猫在猫砂盆与喂食机区域的行为（吃饭、上厕所），按日输出 Markdown 报告 |
| **wikipedia_restapi** | 通过 Wikimedia 官方 REST API 访问维基百科：条目摘要、全文搜索、页面 HTML、修订历史、数学公式检查、媒体列表等（覆盖 145 个 endpoint） |

## 安装

一条命令装到指定的三个 agent：

```bash
npx skills add philosophy912/skills -y -g --agent claude-code codex opencode
```

- `-g` 安装到用户级（所有项目可用），不加则装到当前项目的 `.claude/skills/` 等。
- `--agent` 显式限定只装到这三个 agent；本仓库只支持这三个，不装到其它 agent。
- `npx skills` 会选定一个 agent 作为 universal 宿主（文件本体落在 `~/.agents/skills/<skill>/`），
  其余 agent 软链到同一份。改一次源码所有 agent 同步生效。
- Windows 上用 directory junction 链接，不需要管理员权限；junction 失败自动 fallback 到复制。

> 替换 `philosophy912/skills` 为你的实际路径，如本地 `file:///abs/path/to/repo` 或公司内网 GitLab。

## 平台支持

两个 skill 的**所有入口都是 Python**（不依赖 bash），在 **Windows / Linux / macOS 上原生可用**：

| 平台 | 状态 |
|------|------|
| Linux / macOS | ✅ 原生 |
| Windows | ✅ 原生（cmd / PowerShell / Git Bash 均可） |

命令示例统一用 `python3`；Windows 上若 `python3` 不存在（python.org 安装默认只提供 `python`），改用 `python` 即可。

## 依赖

- **Python ≥ 3.10**（两个 skill 均需）
- **ffmpeg**：仅 cat-video-analyzer 抽帧需要，须在 `PATH` 中（脚本会自动探测常见安装位置，含 Windows）
- **curl**：wikipedia_restapi 需要（Windows 10 1803+ / macOS / Linux 均自带）
- **Pillow**（可选）：`pip install pillow`，启用 cat-video-analyzer 的**帧去重 + 运动检测预筛**（省 40-70% 识别 token）；未装时 `prefilter` 报错（必需步骤）、`extract` 降级为不去重
- **无需 bash**：所有入口都是 Python
- 两个 skill 均通过 Claude 自身的多模态能力 / 网络访问工作，**无需额外 API key**

## 目录结构

```
philosophy-skills/
├── CLAUDE.md                      # 项目协作指南（AI agent 读）
├── pyproject.toml                 # pytest + ruff + coverage 配置
├── docs/
│   ├── spec/                      # 技术文档（配置规范 / 写 skill / 测试指南 / 依赖策略）
│   ├── reference/                 # 参考资料（跨平台环境）
│   └── issue/                     # 缺陷文档（修复 bug 必写）
└── skills/
    ├── cat-video-analyzer/
    │   ├── SKILL.md
    │   ├── conftest.py            # pytest 路径配置
    │   ├── references/            # agent 运行时参考文档
    │   ├── scripts/               # Python 脚本 + catva.py 入口 + requirements.txt
    │   └── tests/                 # 单元测试（覆盖率 ≥90%）
    └── wikipedia_restapi/
        ├── SKILL.md
        ├── conftest.py
        ├── references/
        ├── scripts/               # wikipedia_api.py + setup_config.py + requirements.txt
        └── tests/
```

## 各 skill 配置

所有 skill 的配置统一存放在 `~/.sophia/`（跨平台 `Path.home() / ".sophia"`，Windows 即
`%USERPROFILE%\.sophia\`）：

- **cat-video-analyzer**：`~/.sophia/cat-video-analyzer.json`（首次运行 `CATVA doctor` 自动生成），
  需填入 NAS 上猫砂盆与喂食机两个视频目录，以及 `data.state_path` / `data.raw_dir`（运行时数据
  落盘位置，必填）。`timezone` 在 `~/.sophia/common.json` 里配。报告默认输出到 `~/Documents/cat-reports/`。
- **wikipedia_restapi**：运行 `scripts/setup_config.py` 生成 `~/.sophia/wikipedia_restapi.json`，
  配置 HTTP 代理和默认语言（en / zh / ja …）。也可用环境变量 `WIKI_PROXY` / `WIKI_LANG` 临时覆盖。

详见 [docs/spec/config-spec.md](docs/spec/config-spec.md)。

## 开发

- 结构规范见 [docs/spec/writing-a-skill.md](docs/spec/writing-a-skill.md)
- 测试指南见 [docs/spec/testing-guide.md](docs/spec/testing-guide.md)（每个 skill 脚本覆盖率 ≥90%）
- 依赖策略见 [docs/spec/dependencies.md](docs/spec/dependencies.md)

```bash
# 跑全部测试（CI 等价，含覆盖率门槛 90%）
python3 -m pytest

# Ruff 静态检查
ruff check skills/
ruff format skills/ --check
```

## 许可证

MIT，详见 [LICENSE](LICENSE)。
