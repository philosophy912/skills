"""wikipedia_api 模块测试：配置加载、base URL、路径替换、main 命令构造。

全部 mock subprocess.call，绝不真跑 curl。
"""

import json

import pytest
import wikipedia_api
from wikipedia_api import BASE_HOSTS, ENDPOINTS, base_for, load_config, main, substitute


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """隔离配置文件 + 环境变量。"""
    cfg_file = tmp_path / "wiki.json"
    monkeypatch.setattr(wikipedia_api, "CONFIG", str(cfg_file))
    for k in ("WIKI_PROXY", "WIKI_LANG", "WIKI_UA", "WIKI_CONFIG"):
        monkeypatch.delenv(k, raising=False)
    for env_key, _ in BASE_HOSTS.values():
        monkeypatch.delenv(env_key, raising=False)
    return cfg_file


class TestLoadConfig:
    def test_defaults(self, isolated_config):
        proxy, lang, ua = load_config()
        assert proxy == wikipedia_api.DEFAULT_PROXY
        assert lang == wikipedia_api.DEFAULT_LANG
        assert "wikipedia-restapi-skill" in ua

    def test_config_file(self, isolated_config):
        isolated_config.write_text(
            json.dumps({"proxy": "http://other:8080", "lang": "zh"}), encoding="utf-8"
        )
        proxy, lang, _ua = load_config()
        assert proxy == "http://other:8080"
        assert lang == "zh"

    def test_env_overrides_config(self, isolated_config, monkeypatch):
        isolated_config.write_text(
            json.dumps({"proxy": "http://file:8080", "lang": "en"}), encoding="utf-8"
        )
        monkeypatch.setenv("WIKI_PROXY", "http://env:9090")
        monkeypatch.setenv("WIKI_LANG", "ja")
        proxy, lang, _ = load_config()
        assert proxy == "http://env:9090"
        assert lang == "ja"

    def test_corrupt_config_uses_defaults(self, isolated_config):
        isolated_config.write_text("not json {{{", encoding="utf-8")
        proxy, _lang, _ = load_config()
        assert proxy == wikipedia_api.DEFAULT_PROXY

    def test_ua_env_override(self, isolated_config, monkeypatch):
        monkeypatch.setenv("WIKI_UA", "custom-ua/2.0")
        _, _, ua = load_config()
        assert ua == "custom-ua/2.0"


class TestBaseFor:
    def test_wmf_restbase(self, isolated_config):
        url = base_for("wmf-restbase", "en")
        assert url == "https://en.wikipedia.org/api/rest_v1"

    def test_wmf_restbase_zh(self, isolated_config):
        url = base_for("wmf-restbase", "zh")
        assert "zh.wikipedia.org" in url

    def test_wmf_global_no_lang(self, isolated_config):
        """wmf-restbase-global 不含 {lang}。"""
        url = base_for("wmf-restbase-global", "en")
        assert url == "https://wikimedia.org/api/rest_v1"

    def test_env_override(self, isolated_config, monkeypatch):
        monkeypatch.setenv("WIKI_HOST_WMF_RESTBASE", "https://custom.example.com/api")
        assert base_for("wmf-restbase", "en") == "https://custom.example.com/api"

    def test_all_apis_have_base(self, isolated_config):
        """所有 api 都能生成 base URL。"""
        for api in BASE_HOSTS:
            url = base_for(api, "en")
            assert url.startswith("https://")


class TestSubstitute:
    def test_no_params(self):
        assert substitute("/data/lists/", []) == "/data/lists/"

    def test_one_param(self):
        assert substitute("/page/{title}", ["Berlin"]) == "/page/Berlin"

    def test_multiple_params(self):
        result = substitute("/{a}/{b}", ["x", "y"])
        assert result == "/x/y"

    def test_special_chars_in_replacement(self):
        r"""replacement 里的 \ 不被 re 特殊解析。"""
        result = substitute("/{path}", [r"C:\path\to\file"])
        assert result == r"/C:\path\to\file"


class TestEndpoints:
    def test_endpoints_nonempty(self):
        assert len(ENDPOINTS) > 100

    def test_known_endpoint_exists(self):
        assert ("wmf-restbase", "GET", "page-summary") in ENDPOINTS

    def test_all_endpoints_have_valid_api(self):
        """所有 endpoint 的 api 都在 BASE_HOSTS 里。"""
        for (api, method, name), _path in ENDPOINTS.items():
            assert api in BASE_HOSTS, f"{api} not in BASE_HOSTS ({name})"
            assert method in ("GET", "POST", "PUT", "DELETE", "PATCH")


class TestMain:
    def test_no_args_returns_1(self, capsys):
        assert main([]) == 1

    def test_help_flag(self, capsys):
        assert main(["-h"]) == 0

    def test_list_apis(self, capsys):
        assert main(["--list"]) == 0
        out = capsys.readouterr().out
        assert "wmf-restbase" in out

    def test_too_few_args(self, isolated_config):
        assert main(["wmf-restbase", "GET"]) == 1

    def test_unknown_api(self, isolated_config):
        assert main(["nope", "GET", "page-summary"]) == 2

    def test_unknown_endpoint(self, isolated_config):
        assert main(["wmf-restbase", "GET", "no-such-endpoint"]) == 3

    def test_wrong_param_count(self, isolated_config):
        """page-summary 需要 1 个 path 参数，给 0 个 → 报错。"""
        assert main(["wmf-restbase", "GET", "page-summary"]) == 4

    def test_success(self, isolated_config, monkeypatch):
        """正常流程：mock subprocess.call 验证 curl 命令构造。"""
        captured = []

        def fake_call(cmd):
            captured.append(cmd)
            return 0

        monkeypatch.setattr(wikipedia_api.subprocess, "call", fake_call)
        rc = main(["wmf-restbase", "GET", "page-summary", "Berlin"])
        assert rc == 0
        assert len(captured) == 1
        cmd = captured[0]
        assert cmd[0] == "curl"
        assert cmd[-1] == "https://en.wikipedia.org/api/rest_v1/page/summary/Berlin"
        assert "-X" in cmd
        assert "GET" in cmd

    def test_curl_extra_args(self, isolated_config, monkeypatch):
        """-- 之后的参数原样转发给 curl。"""
        captured = []
        monkeypatch.setattr(
            wikipedia_api.subprocess, "call", lambda cmd: (captured.append(cmd), 0)[1]
        )
        main(["mw-extra", "GET", "search-page", "--", "--data-urlencode", "q=hello", "-G"])
        cmd = captured[0]
        assert "--data-urlencode" in cmd
        assert "q=hello" in cmd
        assert "-G" in cmd

    def test_method_uppercased(self, isolated_config, monkeypatch):
        captured = []
        monkeypatch.setattr(
            wikipedia_api.subprocess, "call", lambda cmd: (captured.append(cmd), 0)[1]
        )
        main(["wmf-restbase", "get", "page-summary", "Berlin"])
        cmd = captured[0]
        idx = cmd.index("-X")
        assert cmd[idx + 1] == "GET"

    def test_proxy_in_cmd(self, isolated_config, monkeypatch):
        isolated_config.write_text(
            json.dumps({"proxy": "http://my-proxy:1234", "lang": "en"}), encoding="utf-8"
        )
        captured = []
        monkeypatch.setattr(
            wikipedia_api.subprocess, "call", lambda cmd: (captured.append(cmd), 0)[1]
        )
        main(["wmf-restbase", "GET", "page-summary", "Berlin"])
        cmd = captured[0]
        idx = cmd.index("-x")
        assert cmd[idx + 1] == "http://my-proxy:1234"


class TestListApis:
    def test_prints_all_apis(self, capsys):
        wikipedia_api.list_apis()
        out = capsys.readouterr().out
        for api in BASE_HOSTS:
            assert api in out
