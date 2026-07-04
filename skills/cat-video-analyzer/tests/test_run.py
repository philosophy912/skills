"""run 模块测试：工具函数与子命令逻辑。"""

from datetime import timedelta, timezone
from pathlib import Path

from scripts import state
from scripts.run import (
    _apply_context_constraint,
    _cleanup_frame_dir,
    _context_for_path,
    _count_for_date,
    _date_range,
    _expand_frame,
    _tz_from_name,
    parse_video_timestamp,
)
from scripts.schema import FrameResult


class TestParseVideoTimestamp:
    def test_underscore_format(self, tmp_path):
        p = tmp_path / "20260611_143000.mp4"
        p.write_bytes(b"x")
        tz = timezone(timedelta(hours=8))
        ts = parse_video_timestamp(p, tz)
        assert ts.year == 2026 and ts.month == 6 and ts.day == 11
        assert ts.hour == 14 and ts.minute == 30

    def test_dash_format(self, tmp_path):
        p = tmp_path / "2026-06-11_14-30-00.mp4"
        p.write_bytes(b"x")
        tz = timezone(timedelta(hours=8))
        ts = parse_video_timestamp(p, tz)
        assert ts.hour == 14

    def test_fallback_to_mtime(self, tmp_path):
        p = tmp_path / "no_timestamp.mp4"
        p.write_bytes(b"x")
        tz = timezone.utc
        ts = parse_video_timestamp(p, tz)
        # 应回退到 mtime（接近现在）
        assert ts.year >= 2026

    def test_invalid_date_in_name_falls_back(self, tmp_path):
        """文件名有 6 位数字但不是合法日期 → 回退 mtime。"""
        p = tmp_path / "99991345_999999.mp4"  # 13月45日 99:99:99 不合法
        p.write_bytes(b"x")
        tz = timezone.utc
        ts = parse_video_timestamp(p, tz)
        # 应回退到 mtime 而非崩溃
        assert ts.year >= 2026


class TestDateRange:
    def test_seven_days(self):
        dates = _date_range("2026-06-11", "2026-06-17")
        assert len(dates) == 7
        assert dates[0] == "2026-06-11"
        assert dates[-1] == "2026-06-17"

    def test_single_day(self):
        dates = _date_range("2026-06-11", "2026-06-11")
        assert dates == ["2026-06-11"]

    def test_reversed_order_handled(self):
        d1 = _date_range("2026-06-17", "2026-06-11")
        d2 = _date_range("2026-06-11", "2026-06-17")
        assert d1 == d2


class TestExpandFrame:
    def test_no_time_range_returns_self(self):
        fr = FrameResult(
            frame_ts="2026-06-11T14:30:00+08:00",
            context="feeder",
            cats=[],
            activity={"type": "eating", "evidence": ""},
        )
        out = _expand_frame(fr, interval=12)
        assert len(out) == 1
        assert out[0] is fr

    def test_time_range_expands(self):
        fr = FrameResult(
            frame_ts="2026-06-11T14:30:00+08:00",
            context="feeder",
            cats=[{"identity": "tabby", "confidence": 0.9}],
            activity={"type": "eating", "evidence": ""},
            time_range=("2026-06-11T14:30:00+08:00", "2026-06-11T14:30:24+08:00"),
        )
        out = _expand_frame(fr, interval=12)
        # 0s, 12s, 24s → 3 帧
        assert len(out) == 3
        assert all(f.activity["type"] == "eating" for f in out)


class TestApplyContextConstraint:
    def test_litter_box_eating_becomes_idle(self):
        d = {"context": "litter_box", "activity": {"type": "eating"}}
        out = _apply_context_constraint(d)
        assert out["activity"]["type"] == "idle"

    def test_feeder_toileting_becomes_idle(self):
        d = {"context": "feeder", "activity": {"type": "toileting"}}
        out = _apply_context_constraint(d)
        assert out["activity"]["type"] == "idle"

    def test_litter_box_toileting_unchanged(self):
        d = {"context": "litter_box", "activity": {"type": "toileting"}}
        assert _apply_context_constraint(d)["activity"]["type"] == "toileting"

    def test_feeder_eating_unchanged(self):
        d = {"context": "feeder", "activity": {"type": "eating"}}
        assert _apply_context_constraint(d)["activity"]["type"] == "eating"


class TestContextForPath:
    def test_litter_box(self):
        class C:
            litter_box_dir = Path("/mnt/nas/litter")
            feeder_dir = Path("/mnt/nas/feeder")

        assert _context_for_path("/mnt/nas/litter/x.mp4", C) == "litter_box"

    def test_feeder(self):
        class C:
            litter_box_dir = Path("/mnt/nas/litter")
            feeder_dir = Path("/mnt/nas/feeder")

        assert _context_for_path("/mnt/nas/feeder/x.mp4", C) == "feeder"

    def test_prefix_conflict_resolved(self):
        """.../litter 不应吃掉 .../litterbox（is_relative_to 修复）。"""

        class C:
            litter_box_dir = Path("/mnt/nas/litter")
            feeder_dir = Path("/mnt/nas/litterbox")

        assert _context_for_path("/mnt/nas/litterbox/x.mp4", C) == "feeder"

    def test_unknown_path_defaults_feeder(self):
        class C:
            litter_box_dir = Path("/mnt/nas/litter")
            feeder_dir = Path("/mnt/nas/feeder")

        assert _context_for_path("/other/path.mp4", C) == "feeder"


class TestCleanupFrameDir:
    def test_deletes_jpgs_and_empty_dir(self, tmp_path):
        d = tmp_path / "catva_abc"
        d.mkdir()
        (d / "frame_000001.jpg").write_bytes(b"x")
        (d / "frame_000002.jpg").write_bytes(b"x")
        removed = _cleanup_frame_dir(d)
        assert len(removed) == 2
        assert not d.exists()  # 空目录被删

    def test_non_catva_dir_kept(self, tmp_path):
        """非 catva_ 前缀的目录：删 jpg 但不删目录。"""
        d = tmp_path / "my_frames"
        d.mkdir()
        (d / "frame_000001.jpg").write_bytes(b"x")
        _cleanup_frame_dir(d)
        assert d.exists()  # 目录保留
        assert not (d / "frame_000001.jpg").exists()  # jpg 删了

    def test_nonexistent_dir_noop(self, tmp_path):
        assert _cleanup_frame_dir(tmp_path / "nope") == []

    def test_non_jpg_kept(self, tmp_path):
        d = tmp_path / "catva_x"
        d.mkdir()
        (d / "notes.txt").write_bytes(b"x")
        _cleanup_frame_dir(d)
        assert (d / "notes.txt").exists()  # 非 jpg 保留


class TestCountForDate:
    def test_counts_processed_and_silent(self, tmp_path):
        """统计当天已处理 + silent 文件数。"""
        tz = timezone(timedelta(hours=8))
        sf = tmp_path / "state.json"
        # 创建两个当天视频文件（文件名含时间戳）
        v1 = tmp_path / "20260611_143000.mp4"
        v1.write_bytes(b"a" * 10)
        v1.touch()
        v2 = tmp_path / "20260611_150000.mp4"
        v2.write_bytes(b"b" * 10)
        v2.touch()
        v3 = tmp_path / "20260612_100000.mp4"
        v3.write_bytes(b"c" * 10)
        v3.touch()
        state.mark_processed(sf, v1, result={"frames": 3})
        state.mark_processed(sf, v2, result={"reason": "silent"}, tag="silent")
        state.mark_processed(sf, v3, result={"frames": 1})
        processed, skipped = _count_for_date(sf, "2026-06-11", tz)
        assert processed == 1
        assert skipped == 1


class TestTzFromName:
    def test_valid_timezone(self):
        tz = _tz_from_name("Asia/Shanghai")
        assert tz is not None

    def test_shanghai_fallback(self, monkeypatch):
        """zoneinfo 不可用时 Shanghai 回退 +8。"""
        import sys

        # 模拟 zoneinfo 不可用
        real_zoneinfo = sys.modules.get("zoneinfo")
        monkeypatch.setitem(sys.modules, "zoneinfo", None)
        try:
            tz = _tz_from_name("Asia/Shanghai")
            assert tz.utcoffset(None) == timedelta(hours=8)
        finally:
            if real_zoneinfo is not None:
                sys.modules["zoneinfo"] = real_zoneinfo

    def test_unknown_falls_back_to_utc_with_warning(self, monkeypatch, recwarn):
        """未知时区回退 UTC 并 warning。"""
        import sys

        real_zoneinfo = sys.modules.get("zoneinfo")
        monkeypatch.setitem(sys.modules, "zoneinfo", None)
        try:
            tz = _tz_from_name("Foo/Bar")
            assert tz.utcoffset(None) == timedelta(0)
            assert len(recwarn) > 0
        finally:
            if real_zoneinfo is not None:
                sys.modules["zoneinfo"] = real_zoneinfo
