"""dedup 模块测试：dHash 帧去重。"""

from PIL import Image

from scripts import dedup


def _make_gradient(path, horizontal=True):
    """创建一张渐变图（水平或垂直）。"""
    img = Image.new("L", (100, 100))
    px = img.load()
    for x in range(100):
        for y in range(100):
            px[x, y] = x if horizontal else y
    img.save(str(path))


class TestDhash:
    def test_same_image_same_hash(self, tmp_path):
        p = tmp_path / "g.jpg"
        _make_gradient(p)
        h1 = dedup._dhash(str(p))
        h2 = dedup._dhash(str(p))
        assert h1 == h2

    def test_identical_copies_hamming_zero(self, tmp_path):
        p1 = tmp_path / "g1.jpg"
        p2 = tmp_path / "g2.jpg"
        _make_gradient(p1)
        _make_gradient(p2)
        assert dedup._hamming(dedup._dhash(str(p1)), dedup._dhash(str(p2))) == 0

    def test_different_orientation_nonzero_hamming(self, tmp_path):
        """左亮右暗 vs 左暗右亮 → dHash 差异大。"""

        def _make_split(path, left_bright):
            img = Image.new("L", (100, 100))
            px = img.load()
            for x in range(100):
                for y in range(100):
                    px[x, y] = 255 if (x < 50) == left_bright else 0
            img.save(str(path))

        p1 = tmp_path / "lb.jpg"
        p2 = tmp_path / "rb.jpg"
        _make_split(p1, left_bright=True)
        _make_split(p2, left_bright=False)
        h = dedup._hamming(dedup._dhash(str(p1)), dedup._dhash(str(p2)))
        assert h > 0


class TestHamming:
    def test_identical_zero(self):
        assert dedup._hamming(0, 0) == 0

    def test_all_bits_different(self):
        assert dedup._hamming(0, 0xFFFFFFFFFFFFFFFF) == 64

    def test_partial(self):
        # 0b0011 vs 0b0101 → 2 bit 不同
        assert dedup._hamming(0b0011, 0b0101) == 2


class TestGroupSimilar:
    def test_empty(self):
        assert dedup.group_similar([]) == []

    def test_single_frame(self, monkeypatch):
        monkeypatch.setattr(dedup, "_dhash", lambda p: 0)
        groups = dedup.group_similar(["a.jpg"])
        assert len(groups) == 1
        assert groups[0].indices == [0]

    def test_merge_identical(self, monkeypatch):
        """所有帧 dHash 相同 → 合并为一组。"""
        monkeypatch.setattr(dedup, "_dhash", lambda p: 0)
        groups = dedup.group_similar(["a.jpg", "b.jpg", "c.jpg"], threshold=5)
        assert len(groups) == 1
        assert groups[0].indices == [0, 1, 2]

    def test_split_different(self, monkeypatch):
        """帧序列 hash 差异大 → 分组。"""
        hashes = [0, 0, 0xFFFF, 0xFFFF]
        idx = [0]

        def mock_dhash(p):
            h = hashes[idx[0]]
            idx[0] += 1
            return h

        monkeypatch.setattr(dedup, "_dhash", mock_dhash)
        groups = dedup.group_similar(["0.jpg", "1.jpg", "2.jpg", "3.jpg"], threshold=5)
        assert len(groups) == 2
        assert groups[0].indices == [0, 1]
        assert groups[1].indices == [2, 3]

    def test_threshold_boundary(self, monkeypatch):
        """hamming == threshold 时合并（<=）。"""
        hashes = [0, 31]  # hamming(0, 31) = bin(31).count("1") = 5 bit
        idx = [0]

        def mock_dhash(p):
            h = hashes[idx[0]]
            idx[0] += 1
            return h

        monkeypatch.setattr(dedup, "_dhash", mock_dhash)
        # threshold=5 → 5 <= 5 → 合并
        groups = dedup.group_similar(["a.jpg", "b.jpg"], threshold=5)
        assert len(groups) == 1
        # threshold=4 → 5 > 4 → 分组
        idx[0] = 0
        groups = dedup.group_similar(["a.jpg", "b.jpg"], threshold=4)
        assert len(groups) == 2

    def test_three_way_split(self, monkeypatch):
        """A A B A A → 三组（中间 B 打断）。"""
        hashes = [0, 0, 0xFF, 0, 0]
        idx = [0]

        def mock_dhash(p):
            h = hashes[idx[0]]
            idx[0] += 1
            return h

        monkeypatch.setattr(dedup, "_dhash", mock_dhash)
        groups = dedup.group_similar(["0", "1", "2", "3", "4"], threshold=5)
        assert len(groups) == 3
        assert groups[0].indices == [0, 1]
        assert groups[1].indices == [2]
        assert groups[2].indices == [3, 4]
