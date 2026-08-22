# -*- coding: utf-8 -*-
"""Regression tests for P0 CLI safety and configuration failures."""

from __future__ import annotations

import io
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

import open_web_intel.cli as cli


class _MemoryConfig:
    def __init__(self, *args, **kwargs):
        self.data = {}
        self.read_only = kwargs.get("read_only", False)

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


def _docker_result(args, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args, returncode, stdout, stderr)


def test_configure_reads_secret_from_stdin_without_echoing_it(
    monkeypatch, capsys
):
    import open_web_intel.config as config_module

    secret = "ghp-secret-from-stdin"
    config = _MemoryConfig()
    monkeypatch.setattr(config_module, "Config", lambda: config)
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(sys, "stdin", io.StringIO(secret + "\n"))
    monkeypatch.setattr(
        sys,
        "argv",
        ["open-web-intel", "configure", "github-token", "--stdin"],
    )

    cli.main()

    assert config.data["github_token"] == secret
    output = capsys.readouterr()
    assert secret not in output.out
    assert secret not in output.err


def test_configure_uses_hidden_prompt_when_no_value_is_given(
    monkeypatch, capsys
):
    import getpass

    import open_web_intel.config as config_module

    class TtyInput(io.StringIO):
        def isatty(self):
            return True

    secret = "ghp-secret-from-prompt"
    config = _MemoryConfig()
    monkeypatch.setattr(config_module, "Config", lambda: config)
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(sys, "stdin", TtyInput())
    monkeypatch.setattr(getpass, "getpass", lambda _prompt: secret)
    monkeypatch.setattr(
        sys,
        "argv",
        ["open-web-intel", "configure", "github-token"],
    )

    cli.main()

    assert config.data["github_token"] == secret
    output = capsys.readouterr()
    assert secret not in output.out
    assert secret not in output.err


def test_setup_uses_hidden_prompts_for_secrets(monkeypatch, capsys):
    import getpass
    import shutil

    import open_web_intel.config as config_module

    github_secret = "ghp-secret-from-setup"
    prompts = []
    config = _MemoryConfig()
    config.config_path = Path("/tmp/open-web-intel-test-config.yaml")

    monkeypatch.setattr(config_module, "Config", lambda: config)
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        getpass,
        "getpass",
        lambda prompt: prompts.append(prompt) or github_secret,
    )

    cli._cmd_setup()

    assert config.data["github_token"] == github_secret
    assert prompts == ["  GITHUB_TOKEN (回车跳过): "]
    output = capsys.readouterr()
    assert github_secret not in output.out
    assert github_secret not in output.err


def test_configure_positional_secret_warns_to_use_safe_input(
    monkeypatch, capsys
):
    import open_web_intel.config as config_module

    config = _MemoryConfig()
    monkeypatch.setattr(config_module, "Config", lambda: config)
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(
        sys,
        "argv",
        ["open-web-intel", "configure", "github-token", "legacy-secret"],
    )

    cli.main()

    assert config.data["github_token"] == "legacy-secret"
    error = capsys.readouterr().err
    assert "deprecated" in error.lower()
    assert "--stdin" in error
    assert "legacy-secret" not in error


def test_configure_rejects_stdin_combined_with_positional_value(
    monkeypatch, capsys
):
    monkeypatch.setattr(
        cli,
        "_cmd_configure",
        lambda _args: pytest.fail("invalid input sources must not configure"),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "open-web-intel",
            "configure",
            "github-token",
            "legacy-secret",
            "--stdin",
        ],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert "--stdin cannot be combined" in capsys.readouterr().err


def test_install_rejects_safe_and_system_together(monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "_cmd_install",
        lambda _args: pytest.fail("conflicting install modes must not run"),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["open-web-intel", "install", "--safe", "--system"],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_install_rejects_unknown_channel_before_side_effects(
    monkeypatch, capsys
):
    """A typo in --channels fails before config or system installation starts."""
    import open_web_intel.config as config_module

    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(
        config_module,
        "Config",
        lambda *_args, **_kwargs: pytest.fail(
            "Config must not be constructed for an invalid channel"
        ),
    )
    monkeypatch.setattr(
        cli,
        "_install_system_deps",
        lambda: pytest.fail("system dependencies must not be installed"),
    )
    monkeypatch.setattr(
        cli.os,
        "makedirs",
        lambda *_args, **_kwargs: pytest.fail(
            "install directories must not be created"
        ),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "open-web-intel",
            "install",
            "--env",
            "local",
            "--channels",
            "twiter",
        ],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert "twiter" in capsys.readouterr().err


def test_doctor_never_installs_or_updates_skill(monkeypatch, capsys):
    """A diagnostic command is read-only and must not mutate agent instructions."""
    import open_web_intel.config as config_module

    monkeypatch.setattr(config_module, "Config", _MemoryConfig)
    monkeypatch.setattr("open_web_intel.doctor.check_all", lambda _config: {})
    monkeypatch.setattr("open_web_intel.doctor.format_report", lambda _results: "report")
    monkeypatch.setattr(
        cli,
        "_install_skill",
        lambda *_args, **_kwargs: pytest.fail("doctor must not install skill"),
    )

    cli._cmd_doctor(Namespace(json=False))

    assert "report" in capsys.readouterr().out


def test_watch_uses_read_only_config(monkeypatch, capsys):
    """Scheduled diagnostics must enforce the same no-write boundary as doctor."""
    import open_web_intel.config as config_module

    created = []

    class RecordingConfig(_MemoryConfig):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created.append(self)

    class _Release:
        status_code = 200

        @staticmethod
        def json():
            return {"tag_name": "v0.0.0", "body": ""}

    monkeypatch.setattr(config_module, "Config", RecordingConfig)
    monkeypatch.setattr(
        "open_web_intel.doctor.check_all",
        lambda _config: {
            "web": {
                "status": "ok",
                "name": "网页",
                "message": "可用",
                "tier": 0,
                "backends": ["本地抓取 (urllib)"],
                "active_backend": "本地抓取 (urllib)",
            }
        },
    )
    monkeypatch.setattr(
        cli,
        "_github_get_with_retry",
        lambda *_args, **_kwargs: (_Release(), None, 1),
    )

    cli._cmd_watch()

    assert len(created) == 1
    assert created[0].read_only is True
    assert "全部正常" in capsys.readouterr().out


def test_system_install_uses_ytdlp_first_user_config(
    monkeypatch, tmp_path
):
    """Installer writes the first config directory that real yt-dlp reads."""
    import shutil

    import open_web_intel.utils.paths as paths

    monkeypatch.setattr(paths.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setattr(
        cli.os.path,
        "expanduser",
        lambda value: str(tmp_path / ".legacy-config")
        if value == "~/.config/yt-dlp"
        else value.replace("~", str(tmp_path)),
    )
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name: f"/usr/bin/{name}"
        if name in {"gh", "node", "npm", "yt-dlp"}
        else None,
    )

    def fake_run(args, **_kwargs):
        if args[-1:] == ["--version"] and args[0].endswith("yt-dlp"):
            return _docker_result(args, stdout="2026.07.04\n")
        return _docker_result(args, stdout="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    cli._install_system_deps()

    config_path = tmp_path / ".config" / "yt-dlp" / "config"
    assert config_path.read_text(encoding="utf-8") == "--js-runtimes node\n"
    assert not (tmp_path / ".legacy-config" / "config").exists()


def test_system_install_uses_existing_apt_without_remote_bootstrap(
    monkeypatch,
):
    """Linux installs only from an already-configured apt package manager."""
    import builtins
    import io
    import platform
    import shutil

    commands = []
    system_source_writes = []
    real_open = builtins.open

    def fake_which(name):
        if name == "apt-get":
            return "/usr/bin/apt-get"
        return None

    def fake_open(path, mode="r", *args, **kwargs):
        if str(path).startswith(("/etc/apt/", "/usr/share/keyrings/")):
            system_source_writes.append((str(path), mode))
            return io.StringIO()
        return real_open(path, mode, *args, **kwargs)

    def fake_run(args, **_kwargs):
        commands.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(shutil, "which", fake_which)
    monkeypatch.setattr(builtins, "open", fake_open)
    monkeypatch.setattr(subprocess, "run", fake_run)

    cli._install_system_deps()

    assert commands == [
        ["/usr/bin/apt-get", "update", "-qq"],
        [
            "/usr/bin/apt-get",
            "install",
            "-y",
            "-qq",
            "gh",
            "nodejs",
            "npm",
        ],
    ]
    assert system_source_writes == []


def test_system_install_stops_after_failed_apt_update(monkeypatch, capsys):
    """A failed apt index refresh blocks the package installation step."""
    import platform
    import shutil

    commands = []
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name: "/usr/bin/apt-get" if name == "apt-get" else None,
    )

    def fake_run(args, **_kwargs):
        commands.append(args)
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="failed")

    monkeypatch.setattr(subprocess, "run", fake_run)

    cli._install_system_deps()

    assert commands == [["/usr/bin/apt-get", "update", "-qq"]]
    output = capsys.readouterr().out
    assert "apt-get update failed" in output
    assert "Installed with apt-get" not in output


def test_system_install_uses_brew_and_checks_each_result(monkeypatch, capsys):
    """Homebrew failures are reported per dependency and never as success."""
    import platform
    import shutil

    commands = []
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name: "/opt/homebrew/bin/brew" if name == "brew" else None,
    )

    def fake_run(args, **_kwargs):
        commands.append(args)
        returncode = 0 if args[-1] == "gh" else 1
        return subprocess.CompletedProcess(
            args,
            returncode,
            stdout="",
            stderr="failed" if returncode else "",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    cli._install_system_deps()

    assert commands == [
        ["/opt/homebrew/bin/brew", "install", "gh"],
        ["/opt/homebrew/bin/brew", "install", "node"],
    ]
    output = capsys.readouterr().out
    assert "✅ gh CLI installed" in output
    assert "[!]  Node.js install failed" in output
    assert "✅ Node.js installed" not in output


def test_install_dry_run_never_suggests_remote_setup_scripts(
    monkeypatch, capsys
):
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _name: None)

    cli._install_system_deps_dryrun()

    output = capsys.readouterr().out
    assert "curl" not in output
    assert "NodeSource" not in output
    assert "apt-get" in output
    assert "brew" in output


@pytest.mark.parametrize(
    "helper",
    [cli._install_system_deps_safe, cli._install_system_deps_dryrun],
)
def test_system_dependency_checks_require_both_node_and_npm(
    monkeypatch, capsys, helper
):
    import shutil

    monkeypatch.setattr(
        shutil,
        "which",
        lambda name: f"/usr/bin/{name}" if name in {"gh", "node"} else None,
    )

    helper()

    output = capsys.readouterr().out
    assert "Node.js" in output
    assert "All system dependencies are installed" not in output
    assert "Node.js: already installed" not in output


@pytest.mark.parametrize(
    "yt_dlp_version",
    [None, "2025.10.22", "not-a-stable-version"],
)
def test_system_install_never_writes_unsupported_ytdlp_flag(
    monkeypatch, tmp_path, yt_dlp_version
):
    """A missing, old, or unknown yt-dlp must not receive a fatal option."""
    import shutil

    import open_web_intel.utils.paths as paths

    monkeypatch.setattr(paths.sys, "platform", "darwin")
    monkeypatch.setattr(paths.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME")

    def fake_which(name):
        if name in {"gh", "node", "npm"}:
            return f"/usr/bin/{name}"
        if name == "yt-dlp" and yt_dlp_version is not None:
            return "/usr/bin/yt-dlp"
        return None

    def fake_run(args, **_kwargs):
        if args[-1:] == ["--version"] and args[0].endswith("yt-dlp"):
            return _docker_result(args, stdout=f"{yt_dlp_version}\n")
        return _docker_result(args, stdout="")

    monkeypatch.setattr(shutil, "which", fake_which)
    monkeypatch.setattr(subprocess, "run", fake_run)

    cli._install_system_deps()

    config_path = tmp_path / ".config" / "yt-dlp" / "config"
    assert not config_path.exists()


def test_configure_missing_value_exits_one(monkeypatch, capsys):
    """A selected config key without a value must fail at the CLI boundary."""
    import open_web_intel.config as config_module

    monkeypatch.setattr(config_module, "Config", _MemoryConfig)
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(
        sys,
        "argv",
        ["open-web-intel", "configure", "github-token"],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 1
    assert "Missing value for github-token" in capsys.readouterr().out


def test_install_dry_run_does_not_create_open_web_intel_directory(
    isolated_home, monkeypatch
):
    monkeypatch.setattr(cli, "_install_system_deps_dryrun", lambda: None)

    cli._cmd_install(
        Namespace(
            env="local",
            proxy="",
            system=True,
            safe=False,
            dry_run=True,
            channels="",
        )
    )

    assert not (isolated_home / ".open-web-intel").exists()
