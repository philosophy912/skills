"""aggregate 模块测试：事件聚合规则。"""

from datetime import datetime, timedelta

from scripts.aggregate import _merge_candidates, _pick_identity, aggregate
from scripts.schema import FrameResult


def _fr(seconds, a_type, identity="", ctx="feeder", evidence=""):
    ts = (datetime(2026, 6, 11, 14, 30, 0) + timedelta(seconds=seconds)).isoformat()
    cats = [{"identity": identity, "confidence": 0.9}] if identity else []
    return FrameResult(
        frame_ts=ts,
        context=ctx,
        cats=cats,
        activity={"type": a_type, "evidence": evidence or a_type},
    )


class TestAggregate:
    def test_empty_input_returns_empty(self):
        assert aggregate([], merge_gap_seconds=30, min_frames=2) == []

    def test_single_eating_event(self):
        frames = [_fr(0, "eating", "tabby"), _fr(12, "eating", "tabby"), _fr(24, "eating", "tabby")]
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=2)
        assert len(evs) == 1
        assert evs[0].type == "eating"
        assert evs[0].identity == "tabby"
        assert evs[0].frame_count == 3

    def test_merge_same_type_within_gap(self):
        """同类事件间隔 < merge_gap 应合并。"""
        frames = [
            _fr(0, "eating", "tabby"),
            _fr(12, "eating", "tabby"),
            _fr(36, "idle"),
            _fr(42, "eating", "tabby"),
        ]  # 距上一 eating 末帧 30s <= 30 → 合并
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=2)
        assert len(evs) == 1
        assert evs[0].frame_count == 3

    def test_split_different_type(self):
        """不同 activity.type 不合并。"""
        frames = [
            _fr(0, "eating", "tabby"),
            _fr(12, "eating", "tabby"),
            _fr(24, "toileting", "black"),
            _fr(36, "toileting", "black"),
        ]
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=2)
        assert len(evs) == 2

    def test_drop_segment_below_min_frames(self):
        """帧数 < min_frames 的事件应被丢弃。"""
        frames = [_fr(0, "eating", "tabby")]  # 单帧
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=2)
        assert len(evs) == 0

    def test_min_frames_by_context(self):
        """min_frames 按 context 分段：猫砂盆 1 帧、喂食机 2 帧。"""
        lb_frames = [
            FrameResult(
                frame_ts=(datetime(2026, 6, 11, 14, 30, 0)).isoformat(),
                context="litter_box",
                cats=[{"identity": "black", "confidence": 0.9}],
                activity={"type": "toileting", "evidence": "刨沙"},
            )
        ]
        # 猫砂盆 1 帧应保留
        evs = aggregate(lb_frames, merge_gap_seconds=30, min_frames={"litter_box": 1, "feeder": 2})
        assert len(evs) == 1
        # 喂食机 1 帧应丢弃
        fd_frames = [
            FrameResult(
                frame_ts=(datetime(2026, 6, 11, 14, 30, 0)).isoformat(),
                context="feeder",
                cats=[{"identity": "tabby", "confidence": 0.9}],
                activity={"type": "eating", "evidence": "吃粮"},
            )
        ]
        evs = aggregate(fd_frames, merge_gap_seconds=30, min_frames={"litter_box": 1, "feeder": 2})
        assert len(evs) == 0

    def test_identity_by_frequency(self):
        """多帧 identity 投票，频次最高的胜出。"""
        frames = [_fr(0, "eating", "tabby"), _fr(12, "eating", "tabby"), _fr(24, "eating", "black")]
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=1)
        assert evs[0].identity == "tabby"

    def test_identity_no_cats_returns_unknown(self):
        frames = [_fr(0, "eating"), _fr(12, "eating")]
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=1)
        assert evs[0].identity == "unknown"

    def test_idle_absent_break_segment(self):
        """idle/absent 打断连续段，后续同类型开新段。"""
        frames = [
            _fr(0, "eating", "tabby"),
            _fr(12, "eating", "tabby"),
            _fr(24, "absent"),
            _fr(120, "eating", "tabby"),
            _fr(132, "eating", "tabby"),
        ]
        # 间隔 96s > 30s → 两个独立事件
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=2)
        assert len(evs) == 2

    def test_events_sorted_by_start_ts(self):
        frames = [
            _fr(120, "eating", "tabby"),
            _fr(12, "eating", "tabby"),
            _fr(132, "eating", "tabby"),
            _fr(24, "eating", "tabby"),
            _fr(25, "idle"),
        ]  # 打断成两个独立事件
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=2)
        assert len(evs) == 2
        assert evs[0].start_ts < evs[-1].start_ts

    def test_duration_seconds(self):
        frames = [_fr(0, "eating", "tabby"), _fr(12, "eating", "tabby"), _fr(24, "eating", "tabby")]
        evs = aggregate(frames, merge_gap_seconds=30, min_frames=1)
        assert evs[0].duration_seconds == 24.0


class TestMergeCandidates:
    def test_empty(self):
        assert _merge_candidates([], gap=30) == []

    def test_merge_within_gap(self):
        from scripts.schema import FrameResult

        cands = [
            [
                FrameResult(
                    frame_ts="2026-06-11T14:30:00+08:00",
                    context="feeder",
                    cats=[],
                    activity={"type": "eating", "evidence": ""},
                )
            ],
            [
                FrameResult(
                    frame_ts="2026-06-11T14:30:20+08:00",
                    context="feeder",
                    cats=[],
                    activity={"type": "eating", "evidence": ""},
                )
            ],
        ]
        merged = _merge_candidates(cands, gap=30)
        assert len(merged) == 1

    def test_split_beyond_gap(self):
        from scripts.schema import FrameResult

        cands = [
            [
                FrameResult(
                    frame_ts="2026-06-11T14:30:00+08:00",
                    context="feeder",
                    cats=[],
                    activity={"type": "eating", "evidence": ""},
                )
            ],
            [
                FrameResult(
                    frame_ts="2026-06-11T14:31:00+08:00",
                    context="feeder",
                    cats=[],
                    activity={"type": "eating", "evidence": ""},
                )
            ],
        ]
        merged = _merge_candidates(cands, gap=30)
        assert len(merged) == 2


class TestPickIdentity:
    def test_frequency_wins(self):
        from scripts.schema import FrameResult

        frames = [
            FrameResult(
                frame_ts="t",
                context="feeder",
                cats=[{"identity": "tabby", "confidence": 0.5}],
                activity={"type": "eating", "evidence": ""},
            ),
            FrameResult(
                frame_ts="t",
                context="feeder",
                cats=[{"identity": "tabby", "confidence": 0.5}],
                activity={"type": "eating", "evidence": ""},
            ),
            FrameResult(
                frame_ts="t",
                context="feeder",
                cats=[{"identity": "black", "confidence": 0.9}],
                activity={"type": "eating", "evidence": ""},
            ),
        ]
        ident, _conf = _pick_identity(frames)
        assert ident == "tabby"

    def test_tie_confidence_wins(self):
        from scripts.schema import FrameResult

        frames = [
            FrameResult(
                frame_ts="t",
                context="feeder",
                cats=[{"identity": "tabby", "confidence": 0.5}],
                activity={"type": "eating", "evidence": ""},
            ),
            FrameResult(
                frame_ts="t",
                context="feeder",
                cats=[{"identity": "black", "confidence": 0.9}],
                activity={"type": "eating", "evidence": ""},
            ),
        ]
        ident, conf = _pick_identity(frames)
        assert ident == "black"
        assert conf == 0.9

    def test_no_cats_unknown(self):
        from scripts.schema import FrameResult

        frames = [
            FrameResult(
                frame_ts="t", context="feeder", cats=[], activity={"type": "eating", "evidence": ""}
            )
        ]
        ident, conf = _pick_identity(frames)
        assert ident == "unknown"
        assert conf == 0.0
