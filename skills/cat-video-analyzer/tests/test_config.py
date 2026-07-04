"""config 模块测试：配置加载与校验。

用 CAT_SOPHIA_DIR 环境变量隔离 ~/.sophia，避免污染用户配置。
"""

import json
from pathlib import Path

import pytest

from scripts import config as cfg


@pytest.fixture
def isolated_sophia(tmp_path, monkeypatch):
    """把 ~/.sophia 重定向到临时目录，隔离测试。"""
    sophia = tmp_path / "sophia"
    sophia.mkdir()
    monkeypatch.setenv("CAT_SOPHIA_DIR", str(sophia))
    # 清掉可能影响测试的环境变量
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
    return sophia


class TestResolveInterval:
    def test_dict_form(self):
        assert cfg._resolve_interval({"litter_box": 6, "feeder": 12}) == {
            "litter_box": 6,
            "feeder": 12,
        }

    def test_int_form_expands(self):
        assert cfg._resolve_interval(10) == {"litter_box": 10, "feeder": 10}

    def test_partial_dict_uses_defaults(self):
        out = cfg._resolve_interval({"litter_box": 8})
        assert out == {"litter_box": 8, "feeder": 12}

    def test_invalid_returns_default(self):
        assert cfg._resolve_interval(None) == {"litter_box": 6, "feeder": 12}

    def test_float_coerces_to_int(self):
        assert cfg._resolve_interval(6.0) == {"litter_box": 6, "feeder": 6}


class TestResolveMinFrames:
    def test_dict_form(self):
        assert cfg._resolve_min_frames({"litter_box": 1, "feeder": 2}) == {
            "litter_box": 1,
            "feeder": 2,
        }

    def test_int_form(self):
        assert cfg._resolve_min_frames(3) == {"litter_box": 3, "feeder": 3}

    def test_invalid_returns_default(self):
        assert cfg._resolve_min_frames(None) == {"litter_box": 1, "feeder": 2}


class TestExpand:
    def test_empty(self):
        assert cfg._expand("") == Path()

    def test_tilde_expansion(self, monkeypatch):
        monkeypatch.setenv("HOME", "/Users/test")
        assert cfg._expand("~/foo") == Path("/Users/test/foo")

    def test_env_var_expansion(self, monkeypatch):
        monkeypatch.setenv("MY_DIR", "/data")
        assert cfg._expand("$MY_DIR/sub") == Path("/data/sub")


class TestLoadAndValidate:
    def test_ensure_default_config_creates_files(self, isolated_sophia):
        cfg.ensure_default_config()
        assert cfg.config_path().exists()
        assert cfg.common_config_path().exists()
        # common.json 含 timezone
        common = json.loads(cfg.common_config_path().read_text(encoding="utf-8"))
        assert "timezone" in common

    def test_load_defaults(self, isolated_sophia, tmp_path):
        # 创建存在的视频目录
        lb = tmp_path / "litter"
        fd = tmp_path / "feeder"
        lb.mkdir()
        fd.mkdir()
        # 写配置
        config_data = {
            "nas": {"litter_box": str(lb), "feeder": str(fd)},
            "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        c = cfg.load()
        assert c.litter_box_dir == lb
        assert c.feeder_dir == fd
        assert c.state_path == tmp_path / "state.json"
        assert c.raw_dir == tmp_path / "raw"
        assert cfg.validate(c) == []

    def test_validate_missing_dirs(self, isolated_sophia):
        c = cfg.load()
        errs = cfg.validate(c)
        assert any("litter_box" in e for e in errs)
        assert any("feeder" in e for e in errs)

    def test_validate_missing_state_path_raw_dir(self, isolated_sophia):
        """data.state_path / raw_dir 为空时报错。"""
        config_data = {
            "nas": {"litter_box": "", "feeder": ""},
            "data": {"state_path": "", "raw_dir": ""},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        c = cfg.load()
        errs = cfg.validate(c)
        assert any("state_path" in e for e in errs)
        assert any("raw_dir" in e for e in errs)

    def test_validate_nonexistent_dir(self, isolated_sophia, tmp_path):
        config_data = {
            "nas": {"litter_box": str(tmp_path / "nope1"), "feeder": str(tmp_path / "nope2")},
            "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        c = cfg.load()
        errs = cfg.validate(c)
        assert any("不存在" in e for e in errs)

    def test_validate_bad_interval(self, isolated_sophia, tmp_path):
        lb = tmp_path / "litter"
        lb.mkdir()
        fd = tmp_path / "feeder"
        fd.mkdir()
        config_data = {
            "nas": {"litter_box": str(lb), "feeder": str(fd)},
            "processing": {"frame_interval_seconds": {"litter_box": 0, "feeder": 12}},
            "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        c = cfg.load()
        errs = cfg.validate(c)
        assert any("litter_box" in e and "≥ 1" in e for e in errs)

    def test_env_var_override(self, isolated_sophia, tmp_path, monkeypatch):
        lb = tmp_path / "lb"
        fd = tmp_path / "fd"
        lb.mkdir()
        fd.mkdir()
        # 配置文件里写一个路径，环境变量覆盖成另一个
        config_data = {
            "nas": {"litter_box": "/old/path", "feeder": "/old/path"},
            "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        monkeypatch.setenv("CAT_NAS_LITTER_BOX", str(lb))
        monkeypatch.setenv("CAT_NAS_FEEDER", str(fd))
        c = cfg.load()
        assert c.litter_box_dir == lb
        assert c.feeder_dir == fd

    def test_timezone_from_common(self, isolated_sophia, tmp_path):
        """timezone 优先从 common.json 读。"""
        cfg.common_config_path().write_text(
            json.dumps({"timezone": "America/New_York"}), encoding="utf-8"
        )
        lb = tmp_path / "litter"
        fd = tmp_path / "feeder"
        lb.mkdir()
        fd.mkdir()
        config_data = {
            "nas": {"litter_box": str(lb), "feeder": str(fd)},
            "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        c = cfg.load()
        assert c.timezone == "America/New_York"

    def test_corrupt_json_ignored(self, isolated_sophia, tmp_path):
        """配置文件 JSON 损坏时按空配置处理。"""
        lb = tmp_path / "litter"
        lb.mkdir()
        fd = tmp_path / "feeder"
        fd.mkdir()
        cfg.config_path().write_text("not valid json {{{", encoding="utf-8")
        c = cfg.load()
        # 不崩溃，返回默认值
        assert c.frame_max_side == 768

    def test_motion_duration_seconds_configurable(self, isolated_sophia, tmp_path):
        lb = tmp_path / "litter"
        lb.mkdir()
        fd = tmp_path / "feeder"
        fd.mkdir()
        config_data = {
            "nas": {"litter_box": str(lb), "feeder": str(fd)},
            "processing": {"motion_duration_seconds": 120},
            "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        c = cfg.load()
        assert c.motion_duration_seconds == 120.0

    def test_max_concurrency_configurable(self, isolated_sophia, tmp_path):
        lb = tmp_path / "litter"
        lb.mkdir()
        fd = tmp_path / "feeder"
        fd.mkdir()
        config_data = {
            "nas": {"litter_box": str(lb), "feeder": str(fd)},
            "model": {"max_concurrency": 8},
            "data": {"state_path": str(tmp_path / "state.json"), "raw_dir": str(tmp_path / "raw")},
        }
        cfg.config_path().write_text(json.dumps(config_data), encoding="utf-8")
        c = cfg.load()
        assert c.max_concurrency == 8


class TestConfigMethods:
    def test_interval_for_known_context(self):
        c = cfg.Config()
        assert c.interval_for("litter_box") == 6
        assert c.interval_for("feeder") == 12

    def test_interval_for_unknown_falls_back(self):
        c = cfg.Config()
        assert c.interval_for("unknown") == 12  # 回退 feeder

    def test_min_frames_for_known_context(self):
        c = cfg.Config()
        assert c.min_frames_for("litter_box") == 1
        assert c.min_frames_for("feeder") == 2
