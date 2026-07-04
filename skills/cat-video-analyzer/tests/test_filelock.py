"""_filelock 模块测试：跨平台文件锁。"""

from scripts._filelock import file_lock


class TestFileLock:
    def test_acquire_release_creates_lockfile(self, tmp_path):
        p = tmp_path / "target.json"
        p.write_text("{}")
        with file_lock(p):
            pass
        # lock 哨兵文件被创建
        assert (tmp_path / "target.json.lock").exists()

    def test_creates_parent_dir(self, tmp_path):
        """目标文件父目录不存在时，lock 文件的父目录会被创建。"""
        p = tmp_path / "sub" / "target.json"
        with file_lock(p):
            pass
        assert (tmp_path / "sub" / "target.json.lock").exists()

    def test_sequential_relock(self, tmp_path):
        """锁释放后可再次加锁（顺序，非嵌套）。"""
        p = tmp_path / "t.json"
        p.write_text("{}")
        with file_lock(p):
            pass
        with file_lock(p):
            pass  # 上一轮已释放，不死锁
