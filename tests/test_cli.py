# -*- coding: utf-8 -*-
"""Tests for OpenWebIntel CLI."""

from argparse import Namespace
from unittest.mock import patch

import pytest
import requests

import open_web_intel.cli as cli
from open_web_intel.cli import main
from open_web_intel.config import Config


class TestCLI:
    def test_version(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            with patch("sys.argv", ["open-web-intel", "version"]):
                main()
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "OpenWebIntel v" in captured.out

    def test_no_command_shows_help(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            with patch("sys.argv", ["open-web-intel"]):
                main()
        assert exc_info.value.code == 0

    def test_doctor_runs(self, capsys):
        with patch(
            "open_web_intel.doctor.check_all",
            return_value={
                "web": {
                    "status": "ok",
                    "name": "网页",
                    "message": "可用",
                    "tier": 0,
                    "backends": ["本地抓取 (urllib)"],
                    "active_backend": "本地抓取 (urllib)",
                }
            },
        ), patch(
            "open_web_intel.doctor.format_report",
            return_value="OpenWebIntel\n✅ 网页可用",
        ), patch("sys.argv", ["open-web-intel", "doctor"]):
            main()
        captured = capsys.readouterr()
        assert "OpenWebIntel" in captured.out
        assert "✅" in captured.out

    def test_doctor_is_read_only_and_never_installs_skill(
        self, monkeypatch, tmp_path, capsys
    ):
        skill_dir = tmp_path / ".agents" / "skills" / "open-web-intel"
        skill_dir.mkdir(parents=True)
        skill_file = skill_dir / "SKILL.md"
        custom_content = "# custom OpenWebIntel skill\n"
        skill_file.write_text(custom_content, encoding="utf-8")

        monkeypatch.setattr(
            cli.os.path,
            "expanduser",
            lambda p: p.replace("~", str(tmp_path)),
        )
        config_dir = tmp_path / ".open-web-intel"
        monkeypatch.setattr(Config, "CONFIG_DIR", config_dir)
        monkeypatch.setattr(Config, "CONFIG_FILE", config_dir / "config.yaml")
        monkeypatch.setattr("open_web_intel.doctor.check_all", lambda config: {})
        monkeypatch.setattr("open_web_intel.doctor.format_report", lambda results: "report")
        install_calls = []
        monkeypatch.setattr(
            cli,
            "_install_skill",
            lambda *args, **kwargs: install_calls.append((args, kwargs)),
        )

        cli._cmd_doctor(Namespace(json=False))

        assert skill_file.read_text(encoding="utf-8") == custom_content
        assert install_calls == []
        assert not config_dir.exists()
        out = capsys.readouterr().out
        assert "report" in out
        assert "Skill installed" not in out
        assert "preserving existing files" not in out
        assert f"Skill installed for Agent: {skill_dir}" not in out

class TestCheckUpdateRetry:
    def test_retry_timeout_classification(self):
        sleeps = []

        def fake_sleep(seconds):
            sleeps.append(seconds)

        with patch("requests.get", side_effect=requests.exceptions.Timeout("timed out")):
            resp, err, attempts = cli._github_get_with_retry(
                "https://api.github.com/test",
                timeout=1,
                retries=3,
                sleeper=fake_sleep,
            )

        assert resp is None
        assert err == "timeout"
        assert attempts == 3
        assert sleeps == [1, 2]

    def test_retry_dns_classification(self):
        error = requests.exceptions.ConnectionError("getaddrinfo failed for api.github.com")
        with patch("requests.get", side_effect=error):
            resp, err, attempts = cli._github_get_with_retry(
                "https://api.github.com/test",
                retries=1,
                sleeper=lambda _x: None,
            )
        assert resp is None
        assert err == "dns"
        assert attempts == 1

    def test_retry_rate_limit_then_success(self):
        sleeps = []

        class R:
            def __init__(self, code, payload=None, headers=None):
                self.status_code = code
                self._payload = payload or {}
                self.headers = headers or {}

            def json(self):
                return self._payload

        sequence = [
            R(429, headers={"Retry-After": "3"}),
            R(200, payload={"tag_name": "v1.5.0"}),
        ]

        with patch("requests.get", side_effect=sequence):
            resp, err, attempts = cli._github_get_with_retry(
                "https://api.github.com/test",
                retries=3,
                sleeper=lambda s: sleeps.append(s),
            )

        assert err is None
        assert resp is not None
        assert resp.status_code == 200
        assert attempts == 2
        assert sleeps == [3.0]

    def test_classify_rate_limit_from_403(self):
        class R:
            status_code = 403
            headers = {"X-RateLimit-Remaining": "0"}

            @staticmethod
            def json():
                return {"message": "API rate limit exceeded"}

        assert cli._classify_github_response_error(R()) == "rate_limit"

    def test_check_update_reports_classified_error(self, capsys):
        with patch("open_web_intel.cli._github_get_with_retry", return_value=(None, "timeout", 3)):
            result = cli._cmd_check_update()

        captured = capsys.readouterr()
        assert result == "error"
        assert "网络超时" in captured.out
        assert "已重试 3 次" in captured.out


class TestVersionCompare:
    def test_newer_remote_triggers_update(self):
        assert cli._is_newer_version("1.5.0", "1.4.2") is True

    def test_equal_versions_no_update(self):
        assert cli._is_newer_version("1.5.0", "1.5.0") is False

    def test_local_ahead_of_release_no_downgrade_prompt(self):
        """发版窗口期本地装了 main(更新)时,不能提示"有更新"诱导降级。"""
        assert cli._is_newer_version("1.4.2", "1.5.0") is False

    def test_unparseable_falls_back_to_inequality(self):
        assert cli._is_newer_version("2026.06-beta", "1.5.0") is True
        assert cli._is_newer_version("1.5.0", "1.5.0-dev") is True


class TestWatchVersionCompare:
    def test_watch_does_not_prompt_downgrade(self, monkeypatch, capsys):
        """watch 与 check-update 同语义:本地领先远端 release 时不提示更新。"""
        class R:
            status_code = 200
            headers = {}

            @staticmethod
            def json():
                return {"tag_name": "v0.9.0", "body": ""}

        monkeypatch.setattr(cli, "_github_get_with_retry", lambda *a, **k: (R(), None, 1))
        monkeypatch.setattr(
            "open_web_intel.doctor.check_all",
            lambda config: {"web": {"status": "ok", "name": "任意网页（本地抓取）", "message": "ok",
                            "tier": 0, "backends": ["本地抓取 (urllib)"], "active_backend": "本地抓取 (urllib)"}},
        )
        cli._cmd_watch()
        out = capsys.readouterr().out
        assert "新版本可用" not in out
        assert "全部正常" in out
