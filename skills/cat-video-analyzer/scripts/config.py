"""配置加载：~/.sophia/ 下的 JSON 配置。

配置目录
========
统一放在 ~/.sophia/（跨平台 Path.home() / ".sophia"，Windows 即 %USERPROFILE%\\.sophia\\）：
- common.json：跨技能通用配置（timezone 等），各 skill 共用
- cat-video-analyzer.json：本技能特有配置（文件名 = 技能名）

运行时数据路径
==============
state / raw 的落盘位置**不自动推断**，在技能配置 data.state_path / data.raw_dir 里
显式指定，且为必填——不配则 doctor 报错、流程不执行。这样用户可自由决定数据放本地盘
还是 NAS / 外挂卷。

配置格式
========
JSON（不用 TOML）。原因：与 ~/.sophia/ 其他技能统一；标准库 json 直接读，无需 tomllib /
tomli 的版本分支；JSON 不支持注释，故模板里用 _comment 字段做说明。

优先级（高→低）：环境变量 > 技能配置文件 > common.json > 代码内默认值。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

SKILL_NAME = "cat-video-analyzer"

DEFAULT_CONFIG = {
    "nas": {"litter_box": "", "feeder": ""},
    "output": {"reports_dir": ""},
    "processing": {
        "frame_interval_seconds": {"litter_box": 6, "feeder": 12},
        "event_merge_gap_seconds": 30,
        "frame_max_side": 768,
        "min_frames": {"litter_box": 1, "feeder": 2},
        "motion_threshold": 2.0,
        "motion_duration_seconds": 60,
        "dedup_enabled": True,
        "dedup_hamming_threshold": 5,
    },
    "data": {"state_path": "", "raw_dir": ""},
    "model": {"provider": "anthropic", "name": "claude-sonnet-4-6", "max_concurrency": 4},
}


def sophia_dir() -> Path:
    """配置根目录：~/.sophia/（跨平台）。

    可被环境变量 CAT_SOPHIA_DIR 覆盖（便于测试隔离 / CI 注入）。
    """
    env = os.environ.get("CAT_SOPHIA_DIR")
    if env:
        return Path(env)
    return Path.home() / ".sophia"


def common_config_path() -> Path:
    return sophia_dir() / "common.json"


def config_path() -> Path:
    """本技能配置文件路径：~/.sophia/cat-video-analyzer.json（可被环境变量覆盖）。"""
    env = os.environ.get("CAT_VIDEO_ANALYZER_CONFIG")
    if env:
        return Path(env)
    return sophia_dir() / f"{SKILL_NAME}.json"


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _resolve_interval(raw) -> dict[str, int]:
    """采样间隔归一化为 {context: seconds}，兼容单一整数或分段表。"""
    default = {"litter_box": 6, "feeder": 12}
    if isinstance(raw, dict):
        out = dict(default)
        out["litter_box"] = int(raw.get("litter_box", default["litter_box"]))
        out["feeder"] = int(raw.get("feeder", default["feeder"]))
        return out
    if isinstance(raw, (int, float)):
        n = int(raw)
        return {"litter_box": n, "feeder": n}
    return default


def _resolve_min_frames(raw) -> dict[str, int]:
    """min_frames 归一化为 {context: n}，兼容单一整数或表。"""
    default = {"litter_box": 1, "feeder": 2}
    if isinstance(raw, dict):
        out = dict(default)
        out["litter_box"] = int(raw.get("litter_box", default["litter_box"]))
        out["feeder"] = int(raw.get("feeder", default["feeder"]))
        return out
    if isinstance(raw, (int, float)):
        n = int(raw)
        return {"litter_box": n, "feeder": n}
    return default


@dataclass
class Config:
    litter_box_dir: Path = Path()
    feeder_dir: Path = Path()
    reports_dir: Path = Path()
    timezone: str = "Asia/Shanghai"
    state_path: Path = Path()  # 必填：data.state_path，state.json 的完整路径
    raw_dir: Path = Path()  # 必填：data.raw_dir，逐帧 jsonl 输出目录
    # 采样间隔：按 context 分段（猫砂盆 6s 救快速进出，喂食机 12s）
    frame_interval_seconds: dict = field(default_factory=lambda: {"litter_box": 6, "feeder": 12})
    event_merge_gap_seconds: int = 30
    dedup_enabled: bool = True
    dedup_hamming_threshold: int = 5
    frame_max_side: int = 768  # 代表帧长边上限，降采样省 token
    min_frames: dict = field(default_factory=lambda: {"litter_box": 1, "feeder": 2})
    motion_threshold: float = 2.0  # 预筛运动检测阈值
    motion_duration_seconds: float = 60.0  # 预筛抽帧时的视频时长假设（定位中/尾帧）
    model_provider: str = "anthropic"
    model_name: str = "claude-sonnet-4-6"
    max_concurrency: int = 4
    raw: dict = field(default_factory=dict)

    def interval_for(self, context: str) -> int:
        """取某 context 的采样间隔（秒）。未知 context 回退 feeder。"""
        return int(
            self.frame_interval_seconds.get(context, self.frame_interval_seconds.get("feeder", 12))
        )

    def min_frames_for(self, context: str) -> int:
        """取某 context 的最短帧数。未知 context 回退 feeder。"""
        return int(self.min_frames.get(context, self.min_frames.get("feeder", 2)))


def _expand(p: str) -> Path:
    """展开路径里的 ~ 和环境变量。"""
    if not p:
        return Path()
    return Path(os.path.expandvars(os.path.expanduser(p)))


def ensure_default_config() -> Path:
    """首次运行：写一份默认配置模板（JSON），关键字段留示例值让用户确认。"""
    path = config_path()
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)

    # 同时确保 common.json 存在（放 timezone 示例）
    common = common_config_path()
    if not common.exists():
        common.parent.mkdir(parents=True, exist_ok=True)
        common.write_text(
            json.dumps({"timezone": "Asia/Shanghai"}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    template = {
        "_comment": (
            "cat-video-analyzer 配置。timezone 在 ~/.sophia/common.json 里配。"
            "data.state_path / data.raw_dir 必填，不配则不执行。"
        ),
        "nas": {"litter_box": "", "feeder": ""},
        "output": {"reports_dir": ""},
        "processing": {
            "frame_interval_seconds": {"litter_box": 6, "feeder": 12},
            "event_merge_gap_seconds": 30,
            "frame_max_side": 768,
            "min_frames": {"litter_box": 1, "feeder": 2},
            "motion_threshold": 2.0,
            "motion_duration_seconds": 60,
            "dedup_enabled": True,
            "dedup_hamming_threshold": 5,
        },
        "data": {
            "state_path": "~/.sophia/cat-video-analyzer/state.json",
            "raw_dir": "~/.sophia/cat-video-analyzer/raw",
        },
        "model": {"provider": "anthropic", "name": "claude-sonnet-4-6", "max_concurrency": 4},
    }
    path.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load() -> Config:
    ensure_default_config()

    # common.json 提供通用字段（timezone 等）
    common = _load_json(common_config_path())
    # 技能特有配置
    file_data = _load_json(config_path())

    nas = file_data.get("nas", {})
    output = file_data.get("output", {})
    proc = file_data.get("processing", {})
    data = file_data.get("data", {})
    model = file_data.get("model", {})

    # 环境变量覆盖（便于 cron/CI 注入，不必改文件）
    litter_box = os.environ.get("CAT_NAS_LITTER_BOX", nas.get("litter_box", ""))
    feeder = os.environ.get("CAT_NAS_FEEDER", nas.get("feeder", ""))
    reports_dir = os.environ.get("CAT_REPORTS_DIR", output.get("reports_dir", ""))

    # timezone 优先从 common.json 读（通用字段），环境变量可临时覆盖
    timezone = os.environ.get("CAT_TIMEZONE", common.get("timezone", "Asia/Shanghai"))

    # state_path / raw_dir 必填，从技能配置读
    state_path = os.environ.get("CAT_STATE_PATH", data.get("state_path", ""))
    raw_dir = os.environ.get("CAT_RAW_DIR", data.get("raw_dir", ""))

    return Config(
        litter_box_dir=_expand(litter_box) if litter_box else Path(),
        feeder_dir=_expand(feeder) if feeder else Path(),
        reports_dir=_expand(reports_dir)
        if reports_dir
        else Path.home() / "Documents" / "cat-reports",
        timezone=timezone,
        state_path=_expand(state_path) if state_path else Path(),
        raw_dir=_expand(raw_dir) if raw_dir else Path(),
        frame_interval_seconds=_resolve_interval(
            proc.get(
                "frame_interval_seconds", DEFAULT_CONFIG["processing"]["frame_interval_seconds"]
            )
        ),
        event_merge_gap_seconds=int(proc.get("event_merge_gap_seconds", 30)),
        dedup_enabled=bool(proc.get("dedup_enabled", True)),
        dedup_hamming_threshold=int(proc.get("dedup_hamming_threshold", 5)),
        frame_max_side=int(proc.get("frame_max_side", 768)),
        min_frames=_resolve_min_frames(
            proc.get("min_frames", DEFAULT_CONFIG["processing"]["min_frames"])
        ),
        motion_threshold=float(proc.get("motion_threshold", 2.0)),
        motion_duration_seconds=float(proc.get("motion_duration_seconds", 60.0)),
        model_provider=model.get("provider", "anthropic"),
        model_name=model.get("name", "claude-sonnet-4-6"),
        max_concurrency=int(model.get("max_concurrency", 4)),
        raw=file_data,
    )


def validate(cfg: Config) -> list[str]:
    """返回错误信息列表；空列表表示配置可用。"""
    errs: list[str] = []
    if str(cfg.litter_box_dir) in (".", ""):
        errs.append(
            "猫砂盆视频目录未配置：请在 ~/.sophia/cat-video-analyzer.json 的 nas.litter_box 填写"
        )
    elif not cfg.litter_box_dir.exists():
        errs.append(f"猫砂盆视频目录不存在: {cfg.litter_box_dir}")
    if str(cfg.feeder_dir) in (".", ""):
        errs.append(
            "喂食机视频目录未配置：请在 ~/.sophia/cat-video-analyzer.json 的 nas.feeder 填写"
        )
    elif not cfg.feeder_dir.exists():
        errs.append(f"喂食机视频目录不存在: {cfg.feeder_dir}")
    # state_path / raw_dir 必填（不自动推断默认目录）
    if str(cfg.state_path) in (".", ""):
        errs.append(
            "data.state_path 未配置：请在 cat-video-analyzer.json 的 data.state_path 填写 state 文件路径"
        )
    if str(cfg.raw_dir) in (".", ""):
        errs.append(
            "data.raw_dir 未配置：请在 cat-video-analyzer.json 的 data.raw_dir 填写 raw 数据目录"
        )
    for ctx in ("litter_box", "feeder"):
        n = cfg.interval_for(ctx)
        if n < 1:
            errs.append(f"frame_interval_seconds.{ctx} 必须 ≥ 1，当前 {n}")
    if cfg.frame_max_side < 0:
        errs.append(f"frame_max_side 必须 ≥ 0（0 表示不降采样），当前 {cfg.frame_max_side}")
    if cfg.max_concurrency < 1:
        errs.append(f"max_concurrency 必须 ≥ 1，当前 {cfg.max_concurrency}")
    return errs


if __name__ == "__main__":  # pragma: no cover
    cfg = load()
    print(f"配置文件:   {config_path()}")
    print(f"common:     {common_config_path()}")
    print(f"猫砂盆目录: {cfg.litter_box_dir}")
    print(f"喂食机目录: {cfg.feeder_dir}")
    print(f"报告目录:   {cfg.reports_dir}")
    print(f"state:      {cfg.state_path}")
    print(f"raw_dir:    {cfg.raw_dir}")
    print(f"时区:       {cfg.timezone}")
    for e in validate(cfg):
        print(f"⚠️  {e}")
