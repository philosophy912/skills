"""schema 模块测试：识别结果校验。"""

from scripts.schema import FrameResult, validate_frame_result


class TestValidateFrameResult:
    def test_valid_full(self):
        d = {
            "frame_ts": "2026-06-11T14:30:00+08:00",
            "context": "litter_box",
            "cats": [{"identity": "black", "confidence": 0.9}],
            "activity": {"type": "toileting", "evidence": "刨沙"},
        }
        assert validate_frame_result(d) == []

    def test_missing_frame_ts(self):
        d = {"context": "feeder", "activity": {"type": "eating"}}
        errs = validate_frame_result(d)
        assert any("frame_ts" in e for e in errs)

    def test_invalid_context(self):
        d = {"frame_ts": "t", "context": "kitchen", "activity": {"type": "eating"}}
        errs = validate_frame_result(d)
        assert any("context" in e for e in errs)

    def test_invalid_activity_type(self):
        d = {"frame_ts": "t", "context": "feeder", "activity": {"type": "sleeping"}}
        errs = validate_frame_result(d)
        assert any("activity.type" in e for e in errs)

    def test_invalid_cat_identity(self):
        d = {
            "frame_ts": "t",
            "context": "feeder",
            "cats": [{"identity": "orange", "confidence": 0.5}],
            "activity": {"type": "eating"},
        }
        errs = validate_frame_result(d)
        assert any("identity" in e for e in errs)

    def test_empty_cats_ok(self):
        d = {"frame_ts": "t", "context": "feeder", "cats": [], "activity": {"type": "absent"}}
        assert validate_frame_result(d) == []


class TestFrameResult:
    def test_default_time_range_none(self):
        fr = FrameResult(frame_ts="t", context="feeder", cats=[], activity={"type": "idle"})
        assert fr.time_range is None

    def test_with_time_range(self):
        fr = FrameResult(
            frame_ts="t",
            context="feeder",
            cats=[],
            activity={"type": "eating"},
            time_range=("t1", "t2"),
        )
        assert fr.time_range == ("t1", "t2")
