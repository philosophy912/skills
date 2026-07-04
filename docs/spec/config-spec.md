# config 规范

所有 skill 的配置统一存放在用户家目录下的 `~/.sophia/`。

## 文件位置

```
~/.sophia/common.json              # 跨技能通用配置
~/.sophia/<skill-name>.json        # 技能特有配置（文件名 = 技能名）
```

跨平台用 `Path.home() / ".sophia"`：
- macOS / Linux：`~/.sophia/`
- Windows：`%USERPROFILE%\.sophia\`

`~/.sophia/` 不进任何仓库（明文配置，可能含路径 / 偏好）。

## common.json

跨技能共用的字段进这里。判断标准：该字段是否被 ≥2 个技能共用——只有一个技能用的字段
**不进** `common.json`，进该技能自己的配置。

当前字段：

| 字段 | 说明 | 示例 |
|------|------|------|
| `timezone` | 时区（IANA 名） | `"Asia/Shanghai"` |

各 skill 加载时优先从 `common.json` 读通用字段，自身配置里不重复定义。

示例：

```json
{
  "timezone": "Asia/Shanghai"
}
```

## 技能配置 <skill-name>.json

文件名与技能名一一对应。如 `cat-video-analyzer` → `~/.sophia/cat-video-analyzer.json`，
`wikipedia_restapi` → `~/.sophia/wikipedia_restapi.json`。不得自定义文件名。

### 运行时数据路径

技能的运行时数据（state、raw 等）**不自动推断默认目录**，而是在技能配置里显式指定，
且为**必填**——不配则该技能不执行。如 `cat-video-analyzer.json`：

```json
{
  "data": {
    "state_path": "~/.sophia/cat-video-analyzer/state.json",
    "raw_dir": "~/.sophia/cat-video-analyzer/raw"
  }
}
```

这样用户可以自由决定数据落盘位置（本地盘 / NAS / 外挂卷），而不是被硬编码到固定目录。

### 配置加载机制

1. 先加载 `~/.sophia/common.json`（拿通用字段，如 `timezone`）。
2. 再加载 `~/.sophia/<skill-name>.json`（拿技能特有字段）。
3. 环境变量覆盖（便于 cron / CI 注入，不必改文件）。
4. 校验必填项（如 `data.state_path` / `data.raw_dir`），缺失则报错不执行。

### 首次运行

技能检测到配置文件不存在时，自动生成一份带默认值的模板（JSON 格式），关键字段留空让
用户填写。`catva doctor` 等环境检查命令会提示配置文件路径与缺失项。

## 安全说明

自用环境，配置明文存储。`~/.sophia/` 不进任何仓库。
