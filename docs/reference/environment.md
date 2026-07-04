# 跨平台开发环境

## 支持矩阵

| 平台 | 状态 | 备注 |
|------|------|------|
| macOS | ✅ 原生 | 开发与运行 |
| Linux | ✅ 原生 | 含 WSL |
| Windows | ✅ 原生 | `cmd` 与 `PowerShell` 均支持 |

## Python 版本

**≥ 3.10**（`pyproject.toml` 的 ruff `target-version = py310`）。

- 用标准库 `tomllib`（3.11+）读 TOML；3.10 用项目内 fallback 解析器（如需要）。
- 不强依赖 `tomli` 等第三方 TOML 库，避免给用户增加 pip 负担。
- 用 `zoneinfo`（3.9+）处理时区。

## 路径处理

- 统一用 `pathlib.Path`，不拼字符串、不硬编码分隔符。
- 用户目录用 `Path.home()`，跨平台自动解析（macOS/Linux `~`，Windows `%USERPROFILE%`）。
- 判断路径归属用 `Path.is_relative_to()`（3.9+），**不要**用 `str.startswith()`（前缀误判）。
- 配置目录统一为 `Path.home() / ".sophia"`。

## 子进程调用

- 用 `subprocess.run(cmd, capture_output=True, text=True, ...)`，禁 `shell=True`。
- Windows 上加 `creationflags=0x08000000`（`CREATE_NO_WINDOW`）避免弹控制台窗口：

```python
def _creation_flags() -> int:
    if sys.platform == "win32":
        return 0x08000000  # CREATE_NO_WINDOW
    return 0
```

- 调用 Python 子进程时用 `sys.executable`，不硬写 `python3`（虚拟环境 / Windows 兼容）。

## 文件 IO

- 读写文本文件**显式指定** `encoding="utf-8"`（Windows 默认 GBK 会炸中文）。
- 写 JSON 用 `ensure_ascii=False` 保留中文可读性。

## 第三方依赖探测

系统级工具（如 `ffmpeg`）用 `shutil.which()` 探测 PATH，找不到时回退常见安装位置：

```python
_FFMPEG_CANDIDATES = [
    "ffmpeg",
    "/usr/local/bin/ffmpeg",
    "/opt/homebrew/bin/ffmpeg",
    "/usr/bin/ffmpeg",
    r"C:\ffmpeg\bin\ffmpeg.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\ffmpeg\bin\ffmpeg.exe"),
]
```

Python 包用 `try/except ImportError` 软探测，缺失时友好提示安装命令，不裸抛
`ModuleNotFoundError`。
