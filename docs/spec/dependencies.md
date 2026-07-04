# 依赖策略

## 原则

1. **标准库优先**。能用标准库解决的，不引入第三方包。
2. **可选依赖软降级**。非核心功能依赖的第三方包（如 `Pillow`）用 `try/except ImportError`
   探测，缺失时降级而非崩溃，并给安装提示。
3. **不擅自安装**。脚本不 `pip install` 任何东西，只提示用户/agent 手动安装。

## 声明

每个 skill 的第三方依赖在该 skill 的 `scripts/requirements.txt` 声明：

```
# skills/cat-video-analyzer/scripts/requirements.txt
Pillow>=10.0
```

## 软降级模式

```python
try:
    from PIL import Image  # type: ignore
    PILLOW_AVAILABLE = True
except ImportError:  # pragma: no cover - 依赖缺失的降级路径
    Image = None  # type: ignore
    PILLOW_AVAILABLE = False


def pillow_install_hint() -> str:
    return "pip install pillow"
```

调用方根据 `PILLOW_AVAILABLE` 决定行为：

- **必需依赖**缺失 → 报错并提示安装命令，不静默降级。
  （如 cat-video-analyzer 的 `prefilter`——连续录像场景下预筛是必需的。）
- **可选依赖**缺失 → 降级为不启用该功能，skill 仍可用。
  （如 cat-video-analyzer 的 `dedup`——未装 Pillow 时输出全部帧，流程不变只是不省 token。）

## 系统级依赖

如 `ffmpeg`、`curl` 等系统工具：

- 用 `shutil.which()` 探测 PATH，找不到时回退常见安装位置。
- 缺失时报错并附上当前平台的安装命令（`brew` / `apt` / `winget`）。
- **不自动安装**——系统级依赖由用户手动装。

## 环境检查

各 skill 提供 `doctor` / 自检子命令，逐项报告依赖就绪状态：

```json
{
  "checks": {
    "python": {"ok": true, "version": "3.10.12"},
    "ffmpeg": {"ok": true, "path": "/opt/homebrew/bin/ffmpeg"},
    "pillow": {"ok": false, "optional": true, "install_hint": "pip install pillow"}
  },
  "ok": true
}
```

`ok` 只看必需项；可选依赖缺失不影响 `ok` 与退出码。
