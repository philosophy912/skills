"""运动检测预筛：在送模型识别前，用极低成本判定一段视频「有没有动过」。

为什么需要
==========
小米摄像头连续录像、NAS 上每分钟一个文件 → 每天 2880 段（2 摄像头 × 24h）。
其中绝大多数段是空场景或猫在睡觉不动。如果无差别地每段都抽帧送 agent
识别，token 会爆（见 references 里的 token 账）。本模块用 ffmpeg 抽极少数
缩略图 + Pillow 算相邻帧像素差，把「整段静止」的段判定为 silent——这些段
不进识别管线，直接在 state 里标记，下次 scan 跳过。

设计要点
========
- 用**一次** ffmpeg 调用抽多帧缩略图（每 10s 一帧，默认 60s 视频 → 约 6-7 帧），
  而非原来的 3 次串行调用（首/中/尾）。进程启动从 3 次降到 1 次，且帧密度提升
  后能捕获 < 30s 的快速活动（如黑猫快速进出砂盆），召回率明显改善。
- 缩略图缩到 32×32 灰度，极小。
- 用「相邻帧差」而非「对背景帧差」：光照渐变是低频全局变化，相邻 10s 几乎
  归零；猫的位移是高频局部变化仍能捕获——故红外夜视渐变不会把空场景误判
  成有运动。
- 阈值 motion_threshold（32×32 灰度相邻帧平均像素差，0-255）。默认 2.0，
  首跑后按 skipped_silent 占比和人工抽查调。
- 纯本地 CPU，不送模型，不消耗多模态 token。
- 视频预期时长由配置 motion_duration_seconds 指定（用于限制最大抽帧数，
  避免超长视频抽太多帧）。

依赖
====
ffmpeg（必需）+ Pillow（必需：预筛依赖它算像素差。Pillow 缺失时本模块不可用，
调用方应让 prefilter 报错提示安装——预筛不是可选优化，是连续录像场景的必需）。
"""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from scripts.extract_frames import _creation_flags, find_ffmpeg

try:
    from PIL import Image, ImageChops, ImageStat  # type: ignore

    PILLOW_AVAILABLE = True
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageChops = None  # type: ignore
    ImageStat = None  # type: ignore
    PILLOW_AVAILABLE = False


_THUMB_SIZE = 32  # 缩略图边长（32×32 灰度），足够判定有无运动，极小
_FRAME_INTERVAL = 10.0  # 抽帧间隔（秒）：每 10s 一帧


@dataclass
class MotionResult:
    has_motion: bool
    max_diff: float  # 相邻帧最大平均像素差（调试用）
    diffs: list[float]  # 各相邻帧差值


def _extract_thumbs(video: Path, out_dir: Path, *, fps: float, max_frames: int) -> list[Path]:
    """用 ffmpeg **一次调用**抽多帧 32×32 灰度 PNG（均匀分布）。

    相比原来的串行 3 次调用（首/中/尾），进程启动从 3 次降到 1 次，且帧密度
    可控（默认每 10s 一帧），能捕获更短的活动。
    """
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video),
        "-vf",
        f"fps={fps},scale={_THUMB_SIZE}:{_THUMB_SIZE}:force_original_aspect_ratio=decrease,"
        f"pad={_THUMB_SIZE}:{_THUMB_SIZE}:(ow-iw)/2:(oh-ih)/2,format=gray",
        "-frames:v",
        str(max_frames),
        "-y",
        str(out_dir / "thumb_%02d.png"),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=_creation_flags())
    if res.returncode != 0:
        return []
    return sorted(out_dir.glob("thumb_*.png"))


def _avg_pixel_diff(a: Path, b: Path) -> float:
    """两张等大灰度图的平均绝对像素差（0-255）。

    用 Pillow 内置的 ImageChops.difference + ImageStat 统计，比逐像素 Python
    循环快数倍（抽帧数从 3 涨到 6-7 后差异更明显）。
    """
    assert Image is not None and ImageChops is not None and ImageStat is not None
    ia = Image.open(a)
    ib = Image.open(b)
    diff = ImageChops.difference(ia, ib)
    stat = ImageStat.Stat(diff)
    # 灰度图只有一个通道；difference 已是绝对值，mean 即平均绝对差
    return float(stat.mean[0]) if stat.mean else 0.0


def detect_motion(
    video: Path,
    *,
    threshold: float = 2.0,
    duration_seconds: float = 60.0,
) -> MotionResult:
    """判定一段视频是否有运动。

    用一次 ffmpeg 调用按固定间隔（10s）抽多帧缩略图，算所有相邻帧的平均像素差，
    最大差 > threshold → 有运动。duration_seconds 用于限制最大抽帧数
    （来自配置 motion_duration_seconds，适配非 60s 的录像时长）。

    Pillow 缺失时抛 RuntimeError（预筛是连续录像场景的必需步骤，不静默降级）。
    """
    if not PILLOW_AVAILABLE:
        raise RuntimeError(
            "预筛需要 Pillow（pip install pillow）。连续录像场景下预筛是必需步骤，"
            "不能跳过——否则每段都送模型识别会导致 token 爆炸。"
        )

    fps = 1.0 / _FRAME_INTERVAL
    # 最大抽帧数 = 预期时长 / 间隔 + 2 帧容错（视频可能比预期稍长）
    max_frames = int(duration_seconds / _FRAME_INTERVAL) + 2

    with tempfile.TemporaryDirectory(prefix="catva_pf_") as td:
        thumbs = _extract_thumbs(video, Path(td), fps=fps, max_frames=max_frames)
        if len(thumbs) < 2:
            # 抽不到足够帧（视频太短/损坏）→ 保守判定为有运动，交给后续流程
            return MotionResult(has_motion=True, max_diff=float("inf"), diffs=[])

        diffs = [_avg_pixel_diff(thumbs[i], thumbs[i + 1]) for i in range(len(thumbs) - 1)]
        max_diff = max(diffs) if diffs else 0.0
        return MotionResult(
            has_motion=max_diff > threshold,
            max_diff=round(max_diff, 3),
            diffs=[round(d, 3) for d in diffs],
        )
