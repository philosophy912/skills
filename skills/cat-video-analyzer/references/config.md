# 配置说明

配置文件在 `~/.sophia/` 下（跨平台 `Path.home() / ".sophia"`，Windows 即
`%USERPROFILE%\.sophia\`）：

| 文件 | 用途 |
|------|------|
| `~/.sophia/common.json` | 跨技能通用配置（如 `timezone`） |
| `~/.sophia/cat-video-analyzer.json` | 本技能特有配置 |

覆盖用的环境变量：

- `CAT_SOPHIA_DIR`：配置根目录（默认 `~/.sophia`，便于测试隔离 / CI 注入）
- `CAT_VIDEO_ANALYZER_CONFIG`：直接指定本技能配置文件完整路径
- `CAT_NAS_LITTER_BOX` / `CAT_NAS_FEEDER`：视频目录（优先级高于配置文件）
- `CAT_REPORTS_DIR`：报告输出目录
- `CAT_STATE_PATH` / `CAT_RAW_DIR`：运行时数据路径（优先级高于配置文件）
- `CAT_TIMEZONE`：时区（优先级高于 `common.json`）

## 配置文件模板

首次运行 `CATVA doctor` 自动生成（JSON 格式）：

```json
{
  "_comment": "cat-video-analyzer 配置。timezone 在 ~/.sophia/common.json 里配。data.state_path / data.raw_dir 必填。",
  "nas": {
    "litter_box": "",
    "feeder": ""
  },
  "output": {
    "reports_dir": ""
  },
  "processing": {
    "frame_interval_seconds": {"litter_box": 6, "feeder": 12},
    "event_merge_gap_seconds": 30,
    "frame_max_side": 768,
    "min_frames": {"litter_box": 1, "feeder": 2},
    "motion_threshold": 2.0,
    "motion_duration_seconds": 60,
    "dedup_enabled": true,
    "dedup_hamming_threshold": 5
  },
  "data": {
    "state_path": "~/.sophia/cat-video-analyzer/state.json",
    "raw_dir": "~/.sophia/cat-video-analyzer/raw"
  },
  "model": {
    "provider": "anthropic",
    "name": "claude-sonnet-4-6",
    "max_concurrency": 4
  }
}
```

`~/.sophia/common.json` 示例：

```json
{
  "timezone": "Asia/Shanghai"
}
```

## 必填项

- `nas.litter_box` / `nas.feeder`：两个视频目录
- `data.state_path`：state 文件完整路径（不自动推断默认目录）
- `data.raw_dir`：逐帧 jsonl 输出目录

不填则 `doctor` 报错、流程不执行。

## 向后兼容

`frame_interval_seconds` 和 `min_frames` 都支持两种写法：

- **单一整数**（老配置）：两个 context 都用它。如 `"frame_interval_seconds": 12`。
- **分段表**（新写法）：按场景独立设置。如 `{"litter_box": 6, "feeder": 12}`。

读到单一整数时自动展开为两个 context 同值。

## 路径写法（跨平台）

配置里的路径支持 `~` 展开（`os.path.expanduser`）和环境变量展开。`pathlib`
同时接受 `/` 和 `\`，所以 Windows 上写正斜杠也行：

```json
{
  "nas": {
    "litter_box": "/Volumes/nas/xiaomi/litter_box",
    "feeder": "/mnt/nas/xiaomi/feeder"
  },
  "data": {
    "state_path": "~/.sophia/cat-video-analyzer/state.json",
    "raw_dir": "~/.sophia/cat-video-analyzer/raw"
  }
}
```

Windows：

```json
{
  "nas": {
    "litter_box": "Z:/xiaomi/litter_box",
    "feeder": "\\\\nas\\xiaomi\\feeder"
  }
}
```

## 各参数调优建议

| 参数 | 调大的影响 | 调小的影响 | 推荐起点 |
|------|-----------|-----------|----------|
| `frame_interval_seconds.litter_box` | 漏短活动、省钱 | 更准、更贵 | 6（救快速进出） |
| `frame_interval_seconds.feeder` | 漏短活动、省钱 | 更准、更贵 | 12 |
| `event_merge_gap_seconds` | 把独立事件误并为一次 | 把一次事件拆成多次 | 30 |
| `frame_max_side` | 每帧更贵，细节更清 | 省 token，细节可能模糊 | 768 |
| `motion_threshold` | 漏轻微活动（多送模型） | 光照噪声误判为运动 | 2.0（按占比调） |
| `motion_duration_seconds` | 预筛抽更多帧（超长视频时） | 尾部帧可能漏 | 60（匹配录像时长） |
| `min_frames.litter_box` | 漏单帧快速进出 | 单帧误判混入 | 1 |
| `min_frames.feeder` | 过滤更多误判 | 漏短吃饭 | 2 |
| `max_concurrency` | 并行更高（吃 CPU/IO） | 并行更低（更慢） | 4 |

## 模型选择

`model.name` 可填任何支持视觉的 Claude 模型（识别由 agent 自身完成，此处仅作记录/调度用）：

- `claude-sonnet-4-6`：性价比首选，视觉够用（默认）
- `claude-opus-4-8`：夜视/模糊画面下更准，成本约 5×

`model.max_concurrency` 控制 `prefilter` / `batch-extract` 的并行度（默认 4）。
