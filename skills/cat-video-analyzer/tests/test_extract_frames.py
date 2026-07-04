"""extract_frames 模块测试：ffmpeg 抽帧（mock subprocess）。"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from scripts import extract_frames


class TestFindFfmpeg:
    def test_found_in_path(self, monkeypatch):
        monkeypatch.setattr(extract_frames.shutil, "which", lambda x: "/usr/local/bin/ffmpeg")
        assert extract_frames.find_ffmpeg() == "/usr/local/bin/ffmpeg"

    def test_fallback_to_candidate(self, monkeypatch, tmp_path):
        monkeypatch.setattr(extract_frames.shutil, "which", lambda x: None)
        fake = tmp_path / "ffmpeg"
        fake.write_text("#!/bin/sh\n")
        monkeypatch.setattr(extract_frames, "_FFMPEG_CANDIDATES", [str(fake)])
        assert extract_frames.find_ffmpeg() == str(fake)

    def test_not_found_raises(self, monkeypatch):
        monkeypatch.setattr(extract_frames.shutil, "which", lambda x: None)
        monkeypatch.setattr(extract_frames, "_FFMPEG_CANDIDATES", [])
        with pytest.raises(FileNotFoundError):
            extract_frames.find_ffmpeg()


class TestFfmpegInstallHint:
    def test_macos(self, monkeypatch):
        monkeypatch.setattr(extract_frames.sys, "platform", "darwin")
        assert "brew" in extract_frames.ffmpeg_install_hint()

    def test_linux(self, monkeypatch):
        monkeypatch.setattr(extract_frames.sys, "platform", "linux")
        assert "apt" in extract_frames.ffmpeg_install_hint()

    def test_windows(self, monkeypatch):
        monkeypatch.setattr(extract_frames.sys, "platform", "win32")
        assert "winget" in extract_frames.ffmpeg_install_hint()


class TestCreationFlags:
    def test_windows_returns_flag(self, monkeypatch):
        monkeypatch.setattr(extract_frames.sys, "platform", "win32")
        assert extract_frames._creation_flags() == 0x08000000

    def test_non_windows_returns_zero(self, monkeypatch):
        monkeypatch.setattr(extract_frames.sys, "platform", "darwin")
        assert extract_frames._creation_flags() == 0


class TestExtract:
    def _make_fake_run(self, n_frames=3):
        def fake_run(cmd, **kwargs):
            pattern = cmd[-1]  # out_dir/frame_%06d.jpg
            for i in range(1, n_frames + 1):
                Path(pattern.replace("%06d", f"{i:06d}")).write_bytes(b"x")
            res = MagicMock()
            res.returncode = 0
            res.stderr = ""
            return res

        return fake_run

    def test_creates_frames(self, tmp_path, monkeypatch):
        monkeypatch.setattr(extract_frames, "find_ffmpeg", lambda: "/fake/ffmpeg")
        monkeypatch.setattr(extract_frames.subprocess, "run", self._make_fake_run(3))
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        frames = extract_frames.extract(video, tmp_path / "out", interval_seconds=12)
        assert len(frames) == 3
        assert frames[0].offset_seconds == 0
        assert frames[1].offset_seconds == 12
        assert frames[2].offset_seconds == 24

    def test_ffmpeg_failure_raises(self, tmp_path, monkeypatch):
        monkeypatch.setattr(extract_frames, "find_ffmpeg", lambda: "/fake/ffmpeg")
        res = MagicMock()
        res.returncode = 1
        res.stderr = "error"
        monkeypatch.setattr(extract_frames.subprocess, "run", lambda *a, **k: res)
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        with pytest.raises(RuntimeError, match="ffmpeg 抽帧失败"):
            extract_frames.extract(video, tmp_path / "out")

    def test_max_side_none_no_scale(self, tmp_path, monkeypatch):
        monkeypatch.setattr(extract_frames, "find_ffmpeg", lambda: "/fake/ffmpeg")
        captured = []

        def fake_run(cmd, **kwargs):
            captured.append(cmd[cmd.index("-vf") + 1])
            res = MagicMock()
            res.returncode = 0
            res.stderr = ""
            return res

        monkeypatch.setattr(extract_frames.subprocess, "run", fake_run)
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        extract_frames.extract(video, tmp_path / "out", max_side=None)
        assert "scale" not in captured[0]

    def test_max_side_adds_scale(self, tmp_path, monkeypatch):
        monkeypatch.setattr(extract_frames, "find_ffmpeg", lambda: "/fake/ffmpeg")
        captured = []

        def fake_run(cmd, **kwargs):
            captured.append(cmd[cmd.index("-vf") + 1])
            res = MagicMock()
            res.returncode = 0
            res.stderr = ""
            return res

        monkeypatch.setattr(extract_frames.subprocess, "run", fake_run)
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        extract_frames.extract(video, tmp_path / "out", max_side=768)
        assert "scale" in captured[0]
        assert "768" in captured[0]

    def test_default_interval(self, tmp_path, monkeypatch):
        """默认 interval_seconds=12。"""
        monkeypatch.setattr(extract_frames, "find_ffmpeg", lambda: "/fake/ffmpeg")
        monkeypatch.setattr(extract_frames.subprocess, "run", self._make_fake_run(2))
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        frames = extract_frames.extract(video, tmp_path / "out")
        assert frames[1].offset_seconds == 12  # 默认间隔
