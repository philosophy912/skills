"""prefilter 模块测试：运动检测预筛（mock ffmpeg）。"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PIL import Image

from scripts import prefilter


class TestAvgPixelDiff:
    def test_identical_images_zero(self, tmp_path):
        p1 = tmp_path / "a.png"
        p2 = tmp_path / "b.png"
        Image.new("L", (32, 32), 128).save(str(p1))
        Image.new("L", (32, 32), 128).save(str(p2))
        assert prefilter._avg_pixel_diff(p1, p2) == 0.0

    def test_different_images_nonzero(self, tmp_path):
        p1 = tmp_path / "a.png"
        p2 = tmp_path / "b.png"
        Image.new("L", (32, 32), 0).save(str(p1))
        Image.new("L", (32, 32), 255).save(str(p2))
        assert prefilter._avg_pixel_diff(p1, p2) == 255.0


class TestExtractThumbs:
    def test_creates_thumbs(self, tmp_path, monkeypatch):
        monkeypatch.setattr(prefilter, "find_ffmpeg", lambda: "/fake/ffmpeg")

        def fake_run(cmd, **kwargs):
            out_dir = Path(cmd[cmd.index("-y") + 1]).parent
            for i in range(3):
                Image.new("L", (32, 32), 128).save(str(out_dir / f"thumb_{i:02d}.png"))
            res = MagicMock()
            res.returncode = 0
            res.stderr = ""
            return res

        monkeypatch.setattr(prefilter.subprocess, "run", fake_run)
        out = tmp_path / "thumbs"
        out.mkdir()
        thumbs = prefilter._extract_thumbs(tmp_path / "v.mp4", out, fps=0.1, max_frames=3)
        assert len(thumbs) == 3

    def test_ffmpeg_failure_returns_empty(self, tmp_path, monkeypatch):
        monkeypatch.setattr(prefilter, "find_ffmpeg", lambda: "/fake/ffmpeg")
        res = MagicMock()
        res.returncode = 1
        res.stderr = "err"
        monkeypatch.setattr(prefilter.subprocess, "run", lambda *a, **k: res)
        out = tmp_path / "thumbs"
        out.mkdir()
        thumbs = prefilter._extract_thumbs(tmp_path / "v.mp4", out, fps=0.1, max_frames=3)
        assert thumbs == []


class TestDetectMotion:
    def test_pillow_missing_raises(self, monkeypatch, tmp_path):
        monkeypatch.setattr(prefilter, "PILLOW_AVAILABLE", False)
        with pytest.raises(RuntimeError, match="Pillow"):
            prefilter.detect_motion(tmp_path / "v.mp4")

    def test_has_motion(self, tmp_path, monkeypatch):
        """max_diff > threshold → 有运动。"""
        thumbs = []
        for i in range(3):
            p = tmp_path / f"t{i}.png"
            Image.new("L", (32, 32), i * 100).save(str(p))  # 0, 100, 200 → 帧差大
            thumbs.append(p)
        monkeypatch.setattr(prefilter, "_extract_thumbs", lambda *a, **k: thumbs)
        mr = prefilter.detect_motion(tmp_path / "v.mp4", threshold=2.0)
        assert mr.has_motion is True
        assert mr.max_diff > 2.0

    def test_no_motion(self, tmp_path, monkeypatch):
        """所有帧相同 → 无运动。"""
        thumbs = []
        for i in range(3):
            p = tmp_path / f"t{i}.png"
            Image.new("L", (32, 32), 128).save(str(p))
            thumbs.append(p)
        monkeypatch.setattr(prefilter, "_extract_thumbs", lambda *a, **k: thumbs)
        mr = prefilter.detect_motion(tmp_path / "v.mp4", threshold=2.0)
        assert mr.has_motion is False
        assert mr.max_diff == 0.0

    def test_insufficient_frames_conservative_motion(self, tmp_path, monkeypatch):
        """帧不足 → 保守判为有运动。"""
        monkeypatch.setattr(prefilter, "_extract_thumbs", lambda *a, **k: [tmp_path / "t0.png"])
        mr = prefilter.detect_motion(tmp_path / "v.mp4", threshold=2.0)
        assert mr.has_motion is True
        assert mr.max_diff == float("inf")

    def test_duration_seconds_affects_max_frames(self, tmp_path, monkeypatch):
        """duration_seconds 控制 max_frames（传给 _extract_thumbs）。"""
        captured = {}

        def fake_extract(video, out_dir, *, fps, max_frames):
            captured["max_frames"] = max_frames
            captured["fps"] = fps
            return []

        monkeypatch.setattr(prefilter, "_extract_thumbs", fake_extract)
        prefilter.detect_motion(tmp_path / "v.mp4", threshold=2.0, duration_seconds=120)
        # 120s / 10s + 2 = 14
        assert captured["max_frames"] == 14
        assert captured["fps"] == 0.1  # 1/10
