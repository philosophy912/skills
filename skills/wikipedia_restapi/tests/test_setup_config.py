"""setup_config 模块测试：引导式配置生成（mock input）。"""

import json

import setup_config


class TestSetupConfig:
    def test_creates_config_with_defaults(self, tmp_path, monkeypatch):
        cfg_file = tmp_path / "wiki.json"
        monkeypatch.setattr(setup_config, "CONFIG", cfg_file)
        # input 返回空 → 用默认值
        inputs = iter(["", ""])
        monkeypatch.setattr("builtins.input", lambda *a, **k: next(inputs))
        assert setup_config.main() == 0
        assert cfg_file.exists()
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
        assert data["proxy"] == setup_config.DEFAULT_PROXY
        assert data["lang"] == setup_config.DEFAULT_LANG

    def test_custom_values(self, tmp_path, monkeypatch):
        cfg_file = tmp_path / "wiki.json"
        monkeypatch.setattr(setup_config, "CONFIG", cfg_file)
        inputs = iter(["http://custom:8080", "zh"])
        monkeypatch.setattr("builtins.input", lambda *a, **k: next(inputs))
        setup_config.main()
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
        assert data["proxy"] == "http://custom:8080"
        assert data["lang"] == "zh"

    def test_existing_config_shown(self, tmp_path, monkeypatch, capsys):
        """已有配置时显示当前值。"""
        cfg_file = tmp_path / "wiki.json"
        cfg_file.write_text(
            json.dumps({"proxy": "http://old:8080", "lang": "fr"}), encoding="utf-8"
        )
        monkeypatch.setattr(setup_config, "CONFIG", cfg_file)
        inputs = iter(["", ""])
        monkeypatch.setattr("builtins.input", lambda *a, **k: next(inputs))
        setup_config.main()
        out = capsys.readouterr().out
        assert "http://old:8080" in out  # 显示当前值
        assert "fr" in out

    def test_overwrites_existing(self, tmp_path, monkeypatch):
        cfg_file = tmp_path / "wiki.json"
        cfg_file.write_text(json.dumps({"proxy": "old", "lang": "en"}), encoding="utf-8")
        monkeypatch.setattr(setup_config, "CONFIG", cfg_file)
        inputs = iter(["http://new:9090", "de"])
        monkeypatch.setattr("builtins.input", lambda *a, **k: next(inputs))
        setup_config.main()
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
        assert data["proxy"] == "http://new:9090"
        assert data["lang"] == "de"
