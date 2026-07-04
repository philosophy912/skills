"""run 模块子命令测试：scan / ingest / report / doctor / extract / batch-extract / prefilter。"""

import argparse
import json

import pytest

from scripts import config as cfg
from scripts import state
from scripts.run import (
    cmd_batch_extract,
    cmd_doctor,
    cmd_extract,
    cmd_ingest,
    cmd_prefilter,
    cmd_report,
    cmd_scan,
    main,
)


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """隔离环境：~/.sophia 指向临时目录，配置文件 + 视频目录就绪。"""
    sophia = tmp_path / "sophia"
    sophia.mkdir()
    monkeypatch.setenv("CAT_SOPHIA_DIR", str(sophia))
    for k in (
        "CAT_VIDEO_ANALYZER_CONFIG",
        "CAT_NAS_LITTER_BOX",
        "CAT_NAS_FEEDER",
        "CAT_REPORTS_DIR",
        "CAT_STATE_PATH",
        "CAT_RAW_DIR",
        "CAT_TIMEZONE",
    ):
        monkeypatch.delenv(k, raising=False)

    lb = tmp_path / "litter"
    fd = tmp_path / "feeder"
    lb.mkdir()
    fd.mkdir()
    config_data = {
        "nas": {"litter_box": str(lb), "feeder": str(fd)},
        "output": {"reports_dir": str(tmp_path / "reports")},
        "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
    }
    (sophia / "cat-video-analyzer.json").write_text(json.dumps(config_data), encoding="utf-8")
    (sophia / "common.json").write_text(json.dumps({"timezone": "Asia/Shanghai"}), encoding="utf-8")
    return tmp_path


def _make_video(path, content=b"x" * 100):
    path.write_bytes(content)
    path.touch()


# ---------- cmd_scan ----------
class TestCmdScan:
    def test_scan_finds_unprocessed(self, isolated_env, capsys):
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        args = argparse.Namespace(date="2026-06-11", force=False)
        assert cmd_scan(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["total"] == 1
        assert out["skipped"] == 0
        assert len(out["todo"]) == 1
        assert out["todo"][0]["context"] == "litter_box"

    def test_scan_skips_processed(self, isolated_env, capsys):
        v = isolated_env / "feeder" / "20260611_080000.mp4"
        _make_video(v)
        c = cfg.load()
        state.mark_processed(c.state_path, v)
        args = argparse.Namespace(date="2026-06-11", force=False)
        cmd_scan(args)
        out = json.loads(capsys.readouterr().out)
        assert out["skipped"] == 1
        assert out["todo"] == []

    def test_scan_force_ignores_state(self, isolated_env, capsys):
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        c = cfg.load()
        state.mark_processed(c.state_path, v)
        args = argparse.Namespace(date="2026-06-11", force=True)
        cmd_scan(args)
        out = json.loads(capsys.readouterr().out)
        assert len(out["todo"]) == 1

    def test_scan_empty_date(self, isolated_env, capsys):
        args = argparse.Namespace(date="2026-06-12", force=False)
        cmd_scan(args)
        out = json.loads(capsys.readouterr().out)
        assert out["total"] == 0
        assert out["todo"] == []


# ---------- cmd_ingest ----------
class TestCmdIngest:
    def test_ingest_writes_frames(self, isolated_env, capsys):
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        results = [
            {
                "frame_ts": "2026-06-11T14:30:00+08:00",
                "context": "litter_box",
                "cats": [{"identity": "black", "confidence": 0.9}],
                "activity": {"type": "toileting", "evidence": "刨沙"},
            }
        ]
        args = argparse.Namespace(
            video=str(v), date="2026-06-11", results=json.dumps(results), cleanup_dir=None
        )
        assert cmd_ingest(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["ingested"] == 1
        # 已标记为已处理
        c = cfg.load()
        assert state.filter_unprocessed(c.state_path, [v]) == []

    def test_ingest_all_rejected_not_marked(self, isolated_env, capsys):
        """第 2 条：全部 reject 时不标记已处理。"""
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        # 全部非法（context 错误）
        results = [{"frame_ts": "t", "context": "kitchen", "activity": {"type": "eating"}}]
        args = argparse.Namespace(
            video=str(v), date="2026-06-11", results=json.dumps(results), cleanup_dir=None
        )
        assert cmd_ingest(args) == 1
        out = json.loads(capsys.readouterr().out)
        assert out["ingested"] == 0
        assert out["rejected"] == 1
        # 未标记已处理 → 下次 scan 会重列
        c = cfg.load()
        assert state.filter_unprocessed(c.state_path, [v]) == [v]

    def test_ingest_time_range_expands(self, isolated_env, capsys):
        """带 time_range 的代表帧按采样间隔扩展。"""
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        results = [
            {
                "frame_ts": "2026-06-11T14:30:00+08:00",
                "context": "litter_box",
                "cats": [{"identity": "black", "confidence": 0.9}],
                "activity": {"type": "toileting", "evidence": "刨沙"},
                "time_range": ["2026-06-11T14:30:00+08:00", "2026-06-11T14:30:24+08:00"],
            }
        ]
        args = argparse.Namespace(
            video=str(v), date="2026-06-11", results=json.dumps(results), cleanup_dir=None
        )
        cmd_ingest(args)
        out = json.loads(capsys.readouterr().out)
        # 6s 间隔，0-24s → 5 帧（0,6,12,18,24）
        assert out["ingested"] == 5
        assert out["expanded_by_dedup"] == 4

    def test_ingest_context_constraint(self, isolated_env, capsys):
        """litter_box 的 eating 被强转为 idle。"""
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        results = [
            {
                "frame_ts": "2026-06-11T14:30:00+08:00",
                "context": "litter_box",
                "cats": [{"identity": "tabby", "confidence": 0.9}],
                "activity": {"type": "eating", "evidence": "低头"},
            }
        ]
        args = argparse.Namespace(
            video=str(v), date="2026-06-11", results=json.dumps(results), cleanup_dir=None
        )
        cmd_ingest(args)
        c = cfg.load()
        raw_file = c.raw_dir / "2026-06-11.jsonl"
        line = json.loads(raw_file.read_text(encoding="utf-8").strip())
        assert line["activity"]["type"] == "idle"  # 被约束

    def test_ingest_results_from_file(self, isolated_env, capsys, tmp_path):
        """--results @文件路径。"""
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        rf = tmp_path / "results.json"
        rf.write_text(
            json.dumps(
                [
                    {
                        "frame_ts": "2026-06-11T14:30:00+08:00",
                        "context": "litter_box",
                        "cats": [],
                        "activity": {"type": "absent"},
                    }
                ]
            ),
            encoding="utf-8",
        )
        args = argparse.Namespace(
            video=str(v), date="2026-06-11", results=f"@{rf}", cleanup_dir=None
        )
        assert cmd_ingest(args) == 0

    def test_ingest_cleanup_dir(self, isolated_env, capsys, tmp_path):
        """第 7 条：ingest 成功后清理临时帧目录。"""
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        cleanup = tmp_path / "catva_test"
        cleanup.mkdir()
        (cleanup / "frame_000001.jpg").write_bytes(b"x")
        results = [
            {
                "frame_ts": "2026-06-11T14:30:00+08:00",
                "context": "litter_box",
                "cats": [],
                "activity": {"type": "absent"},
            }
        ]
        args = argparse.Namespace(
            video=str(v), date="2026-06-11", results=json.dumps(results), cleanup_dir=str(cleanup)
        )
        cmd_ingest(args)
        out = json.loads(capsys.readouterr().out)
        assert out["cleaned_files"] == 1
        assert not cleanup.exists()


# ---------- cmd_report ----------
class TestCmdReport:
    def test_report_single_date(self, isolated_env, capsys):
        c = cfg.load()
        c.raw_dir.mkdir(parents=True, exist_ok=True)
        lines = [
            json.dumps(
                {
                    "frame_ts": f"2026-06-11T07:30:{s:02d}+08:00",
                    "context": "feeder",
                    "cats": [{"identity": "tabby", "confidence": 0.9}],
                    "activity": {"type": "eating", "evidence": "吃粮"},
                }
            )
            for s in (0, 12)
        ]  # 2 帧 eating，满足 min_frames.feeder=2
        (c.raw_dir / "2026-06-11.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        args = argparse.Namespace(date="2026-06-11", from_date=None, to_date=None)
        assert cmd_report(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["events"] >= 1
        assert "report_path" in out

    def test_report_date_range(self, isolated_env, capsys):
        c = cfg.load()
        c.raw_dir.mkdir(parents=True, exist_ok=True)
        for d in ("2026-06-11", "2026-06-12"):
            lines = [
                json.dumps(
                    {
                        "frame_ts": f"{d}T07:30:{s:02d}+08:00",
                        "context": "feeder",
                        "cats": [{"identity": "tabby", "confidence": 0.9}],
                        "activity": {"type": "eating", "evidence": "吃粮"},
                    }
                )
                for s in (0, 12)
            ]
            (c.raw_dir / f"{d}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        args = argparse.Namespace(date=None, from_date="2026-06-11", to_date="2026-06-12")
        assert cmd_report(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert "~" in out["title"]

    def test_report_missing_args(self, isolated_env, capsys):
        args = argparse.Namespace(date=None, from_date=None, to_date=None)
        assert cmd_report(args) == 1

    def test_report_no_events(self, isolated_env, capsys):
        args = argparse.Namespace(date="2026-06-11", from_date=None, to_date=None)
        assert cmd_report(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["events"] == 0


# ---------- cmd_doctor ----------
class TestCmdDoctor:
    def test_doctor_reports(self, isolated_env, capsys):
        args = argparse.Namespace()
        cmd_doctor(args)
        out = json.loads(capsys.readouterr().out)
        assert "checks" in out
        assert "python" in out["checks"]
        assert "ffmpeg" in out["checks"]
        assert "config" in out["checks"]
        assert "pillow" in out["checks"]
        # config 应该 ok（isolated_env 配好了）
        assert out["checks"]["config"]["ok"] is True
        # rc 取决于 ffmpeg，不硬断言

    def test_doctor_config_path_shown(self, isolated_env, capsys):
        cmd_doctor(argparse.Namespace())
        out = json.loads(capsys.readouterr().out)
        assert "config_path" in out["checks"]["config"]
        assert "state_path" in out["checks"]["config"]
        assert "raw_dir" in out["checks"]["config"]


# ---------- cmd_extract ----------
class TestCmdExtract:
    def test_video_not_found(self, isolated_env, capsys):
        args = argparse.Namespace(video="/nope.mp4", context="feeder", out=None)
        assert cmd_extract(args) == 1

    def test_extract_success(self, isolated_env, capsys, monkeypatch):
        v = isolated_env / "feeder" / "20260611_080000.mp4"
        _make_video(v)
        from scripts.extract_frames import ExtractedFrame

        def fake_extract(video, out_dir, **kwargs):
            out_dir.mkdir(parents=True, exist_ok=True)
            for i in range(2):
                (out_dir / f"frame_{i + 1:06d}.jpg").write_bytes(b"x")
            return [
                ExtractedFrame(path=out_dir / f"frame_{i + 1:06d}.jpg", offset_seconds=i * 12)
                for i in range(2)
            ]

        # run.py 顶部 `from scripts.extract_frames import extract`，需 patch run.extract
        monkeypatch.setattr("scripts.run.extract", fake_extract)
        from scripts import dedup

        monkeypatch.setattr(dedup, "PILLOW_AVAILABLE", True)
        monkeypatch.setattr(
            dedup,
            "group_similar",
            lambda paths, threshold=5: [dedup.FrameGroup([i]) for i in range(len(paths))],
        )
        args = argparse.Namespace(video=str(v), context="feeder", out=None)
        assert cmd_extract(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["frame_count"] == 2


# ---------- cmd_batch_extract ----------
class TestCmdBatchExtract:
    def test_batch_extract(self, isolated_env, capsys, monkeypatch):
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        from scripts.extract_frames import ExtractedFrame

        def fake_extract(video, out_dir, **kwargs):
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "frame_000001.jpg").write_bytes(b"x")
            return [ExtractedFrame(path=out_dir / "frame_000001.jpg", offset_seconds=0)]

        monkeypatch.setattr("scripts.run.extract", fake_extract)
        from scripts import dedup

        monkeypatch.setattr(dedup, "PILLOW_AVAILABLE", True)
        monkeypatch.setattr(
            dedup,
            "group_similar",
            lambda paths, threshold=5: [dedup.FrameGroup([i]) for i in range(len(paths))],
        )
        args = argparse.Namespace(date="2026-06-11")
        assert cmd_batch_extract(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["videos"] == 1


# ---------- cmd_prefilter ----------
class TestCmdPrefilter:
    def test_prefilter_no_pillow(self, isolated_env, capsys, monkeypatch):
        from scripts import prefilter

        monkeypatch.setattr(prefilter, "PILLOW_AVAILABLE", False)
        args = argparse.Namespace(date="2026-06-11", recheck_silent=False)
        assert cmd_prefilter(args) == 1

    def test_prefilter_motion(self, isolated_env, capsys, monkeypatch):
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        from scripts import prefilter
        from scripts.prefilter import MotionResult

        monkeypatch.setattr(prefilter, "PILLOW_AVAILABLE", True)
        monkeypatch.setattr(
            prefilter,
            "detect_motion",
            lambda *a, **k: MotionResult(has_motion=True, max_diff=5.0, diffs=[5.0]),
        )
        args = argparse.Namespace(date="2026-06-11", recheck_silent=False)
        assert cmd_prefilter(args) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["motion_count"] == 1
        assert out["skipped_silent"] == 0

    def test_prefilter_silent_marked(self, isolated_env, capsys, monkeypatch):
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        from scripts import prefilter
        from scripts.prefilter import MotionResult

        monkeypatch.setattr(prefilter, "PILLOW_AVAILABLE", True)
        monkeypatch.setattr(
            prefilter,
            "detect_motion",
            lambda *a, **k: MotionResult(has_motion=False, max_diff=0.5, diffs=[0.5]),
        )
        args = argparse.Namespace(date="2026-06-11", recheck_silent=False)
        cmd_prefilter(args)
        out = json.loads(capsys.readouterr().out)
        assert out["skipped_silent"] == 1
        # silent 段已标记
        c = cfg.load()
        assert str(v) in state.silent_paths(c.state_path)

    def test_prefilter_recheck_silent(self, isolated_env, capsys, monkeypatch):
        v = isolated_env / "litter" / "20260611_143000.mp4"
        _make_video(v)
        c = cfg.load()
        state.mark_processed(c.state_path, v, tag="silent")
        from scripts import prefilter
        from scripts.prefilter import MotionResult

        monkeypatch.setattr(prefilter, "PILLOW_AVAILABLE", True)
        monkeypatch.setattr(
            prefilter,
            "detect_motion",
            lambda *a, **k: MotionResult(has_motion=True, max_diff=5.0, diffs=[5.0]),
        )
        args = argparse.Namespace(date="2026-06-11", recheck_silent=True)
        cmd_prefilter(args)
        out = json.loads(capsys.readouterr().out)
        assert out["recheck_silent"] is True
        assert out["motion_count"] == 1


# ---------- main 入口 ----------
class TestMain:
    def test_no_args_errors(self):
        with pytest.raises(SystemExit):
            main([])

    def test_doctor_via_main(self, isolated_env):
        assert main(["doctor"]) in (0, 1)

    def test_catva_entry_importable(self):
        """catva.py 入口可 import（sys.path 设置 + run.main 可用）。"""
        import scripts.catva

        assert hasattr(scripts.catva, "main")
