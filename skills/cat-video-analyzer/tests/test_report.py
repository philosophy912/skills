"""report 模块测试：报告渲染。"""

from scripts.aggregate import CatEvent
from scripts.report import _fmt_duration, _fmt_ts, _safe_filename, render, summarize, write_report


def _evt(
    type_="eating",
    identity="tabby",
    start="2026-06-11T07:30:12+08:00",
    end="2026-06-11T07:34:00+08:00",
    duration=228,
    evidence="吃粮",
):
    return CatEvent(
        type=type_,
        start_ts=start,
        end_ts=end,
        duration_seconds=duration,
        identity=identity,
        identity_confidence=0.9,
        frame_count=5,
        evidence_samples=[evidence],
    )


class TestSummarize:
    def test_single_event(self):
        stats = summarize([_evt()])
        assert stats[("tabby", "eating")]["count"] == 1
        assert stats[("tabby", "eating")]["total_seconds"] == 228

    def test_multiple_events_accumulate(self):
        evs = [_evt(duration=100), _evt(duration=200)]
        stats = summarize(evs)
        assert stats[("tabby", "eating")]["count"] == 2
        assert stats[("tabby", "eating")]["total_seconds"] == 300


class TestFmtDuration:
    def test_zero(self):
        assert _fmt_duration(0) == "0分00秒"

    def test_under_minute(self):
        assert _fmt_duration(45) == "0分45秒"

    def test_over_minute(self):
        assert _fmt_duration(228) == "3分48秒"

    def test_rounding(self):
        assert _fmt_duration(45.6) == "0分46秒"


class TestFmtTs:
    def test_valid_iso(self):
        assert _fmt_ts("2026-06-11T07:30:12+08:00") == "07:30:12"

    def test_invalid_returns_original(self):
        assert _fmt_ts("not-a-date") == "not-a-date"


class TestSafeFilename:
    def test_single_date(self):
        assert _safe_filename("2026-06-11") == "2026-06-11"

    def test_range(self):
        assert _safe_filename("2026-06-11 ~ 2026-06-17") == "2026-06-11_to_2026-06-17"


class TestRender:
    def test_title_in_output(self):
        out = render("2026-06-11", [_evt()])
        assert "2026-06-11" in out

    def test_processed_skipped_counts(self):
        out = render("2026-06-11", [_evt()], processed_files=120, skipped_files=3)
        assert "**120**" in out
        assert "**3**" in out

    def test_no_events_renders_placeholder(self):
        out = render("2026-06-11", [])
        assert "本日无活动" in out

    def test_timeline_present(self):
        out = render("2026-06-11", [_evt(evidence="狸花低头吃粮")])
        assert "时间线" in out
        assert "狸花低头吃粮" in out

    def test_regen_cmd_single_date(self):
        out = render("2026-06-11", [_evt()])
        assert "CATVA report --date 2026-06-11" in out

    def test_regen_cmd_range(self):
        out = render("2026-06-11 ~ 2026-06-17", [_evt()])
        assert "CATVA report --from 2026-06-11 --to 2026-06-17" in out

    def test_evidence_truncated_to_40(self):
        long_ev = "这" * 100
        out = render("2026-06-11", [_evt(evidence=long_ev)])
        # 证据截断 40 字
        assert "这" * 40 in out
        assert "这" * 41 not in out

    def test_both_cats_sections(self):
        evs = [
            _evt(identity="tabby"),
            CatEvent(
                type="toileting",
                start_ts="t",
                end_ts="t",
                duration_seconds=60,
                identity="black",
                identity_confidence=0.8,
                frame_count=3,
                evidence_samples=[],
            ),
        ]
        out = render("2026-06-11", evs)
        assert "狸花猫" in out
        assert "黑猫" in out


class TestWriteReport:
    def test_writes_file(self, tmp_path):
        out = write_report(tmp_path, "2026-06-11", [_evt()])
        assert out.exists()
        assert out.name == "2026-06-11.md"
        assert "2026-06-11" in out.read_text(encoding="utf-8")

    def test_range_filename(self, tmp_path):
        out = write_report(tmp_path, "2026-06-11 ~ 2026-06-17", [_evt()])
        assert out.name == "2026-06-11_to_2026-06-17.md"

    def test_creates_reports_dir(self, tmp_path):
        reports = tmp_path / "deep" / "nested"
        out = write_report(reports, "2026-06-11", [])
        assert out.exists()
