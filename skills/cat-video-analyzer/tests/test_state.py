"""state 模块测试：增量去重指纹。"""

from pathlib import Path

from scripts import state


def _make_video(path: Path, content: bytes = b"x" * 100):
    path.write_bytes(content)
    path.touch()  # 确保新 mtime


class TestState:
    def test_first_run_unprocessed(self, tmp_path):
        fake = tmp_path / "fake.mp4"
        _make_video(fake)
        sf = tmp_path / "state.json"
        assert state.filter_unprocessed(sf, [fake]) == [fake]

    def test_mark_then_filter(self, tmp_path):
        fake = tmp_path / "fake.mp4"
        _make_video(fake)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, fake, result={"events": 0})
        assert state.filter_unprocessed(sf, [fake]) == []

    def test_content_change_reprocess(self, tmp_path):
        fake = tmp_path / "fake.mp4"
        _make_video(fake, b"x" * 100)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, fake)
        # 内容 + 大小变了 → 重新处理
        _make_video(fake, b"y" * 200)
        assert state.filter_unprocessed(sf, [fake]) == [fake]

    def test_force_ignores_state(self, tmp_path):
        fake = tmp_path / "fake.mp4"
        _make_video(fake)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, fake)
        records = state.load(sf)["records"]
        assert state.is_processed(records, fake, force=True) is False

    def test_deleted_file_treated_as_processed(self, tmp_path):
        fake = tmp_path / "fake.mp4"
        _make_video(fake)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, fake)
        fake.unlink()  # 删除文件
        records = state.load(sf)["records"]
        # 文件不存在 → 视为已处理（不让 skill 反复报错）
        assert state.is_processed(records, fake) is True

    def test_silent_tag(self, tmp_path):
        fake = tmp_path / "silent.mp4"
        _make_video(fake)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, fake, result={"reason": "silent"}, tag="silent")
        silent = state.silent_paths(sf)
        assert str(fake) in silent

    def test_clear_silent(self, tmp_path):
        fake1 = tmp_path / "s1.mp4"
        fake2 = tmp_path / "s2.mp4"
        _make_video(fake1)
        _make_video(fake2)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, fake1, tag="silent")
        state.mark_processed(sf, fake2, tag="silent")
        removed = state.clear_silent(sf, [str(fake1)])
        assert removed == 1
        silent = state.silent_paths(sf)
        assert str(fake1) not in silent
        assert str(fake2) in silent

    def test_clear_silent_only_deletes_silent(self, tmp_path):
        """clear_silent 不误删真正识别过的记录。"""
        fake = tmp_path / "real.mp4"
        _make_video(fake)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, fake, result={"frames": 5})  # 非 silent
        removed = state.clear_silent(sf, [str(fake)])
        assert removed == 0
        records = state.load(sf)["records"]
        assert str(fake) in records

    def test_corrupt_state_backup_rebuild(self, tmp_path):
        sf = tmp_path / "state.json"
        sf.write_text("not valid json {{{", encoding="utf-8")
        data = state.load(sf)
        assert data == {"version": 1, "records": {}}
        # 备份文件存在
        backups = list(tmp_path.glob("state.corrupt-*.json"))
        assert len(backups) == 1

    def test_load_nonexistent(self, tmp_path):
        sf = tmp_path / "state.json"
        data = state.load(sf)
        assert data == {"version": 1, "records": {}}

    def test_fingerprint(self, tmp_path):
        fake = tmp_path / "f.mp4"
        _make_video(fake, b"hello")
        mtime, size = state.fingerprint(fake)
        assert size == 5
        assert mtime > 0

    def test_fingerprint_missing_raises(self, tmp_path):
        import pytest

        with pytest.raises(FileNotFoundError):
            state.fingerprint(tmp_path / "nope.mp4")

    def test_save_then_load(self, tmp_path):
        sf = tmp_path / "state.json"
        data = {"version": 1, "records": {"/a.mp4": {"mtime": 1.0, "size": 10}}}
        state.save(sf, data)
        loaded = state.load(sf)
        assert "/a.mp4" in loaded["records"]

    def test_filter_unprocessed_mixed(self, tmp_path):
        f1 = tmp_path / "a.mp4"
        f2 = tmp_path / "b.mp4"
        _make_video(f1)
        _make_video(f2)
        sf = tmp_path / "state.json"
        state.mark_processed(sf, f1)
        result = state.filter_unprocessed(sf, [f1, f2])
        assert result == [f2]
