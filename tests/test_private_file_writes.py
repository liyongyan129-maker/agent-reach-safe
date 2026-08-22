"""Security regressions for local credential and tool configuration writes."""

from __future__ import annotations

import os
import stat
import subprocess
from argparse import Namespace

import pytest

from open_web_intel import cli
from open_web_intel.utils import paths


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission semantics")
def test_atomic_private_text_write_is_0600(tmp_path):
    target = tmp_path / "private" / "secret.txt"

    paths.atomic_write_private_text(target, "secret")

    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert stat.S_IMODE(target.parent.stat().st_mode) == 0o700


def test_atomic_private_text_write_preserves_old_file_on_replace_failure(
    tmp_path, monkeypatch
):
    target = tmp_path / "private" / "secret.txt"
    target.parent.mkdir()
    target.write_text("keep-old", encoding="utf-8")

    def fail_replace(*_args, **_kwargs):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(paths.os, "replace", fail_replace)

    with pytest.raises(OSError, match="replace failure"):
        paths.atomic_write_private_text(target, "new-secret")

    assert target.read_text(encoding="utf-8") == "keep-old"
    assert list(target.parent.glob(".secret.txt.*.tmp")) == []


def test_ytdlp_config_write_refuses_target_symlink(
    tmp_path, monkeypatch, capsys
):
    import shutil

    import open_web_intel.utils.paths as paths

    monkeypatch.setattr(paths.sys, "platform", "darwin")
    monkeypatch.setattr(
        paths.Path,
        "home",
        classmethod(lambda cls: tmp_path),
    )
    monkeypatch.delenv("XDG_CONFIG_HOME")
    config_path = tmp_path / ".config" / "yt-dlp" / "config"
    config_path.parent.mkdir(parents=True)
    victim = tmp_path / "victim.conf"
    victim.write_text("# keep unchanged\n", encoding="utf-8")
    try:
        config_path.symlink_to(victim)
    except OSError:
        pytest.skip("symlinks are not supported on this platform")

    def fake_which(name):
        if name in {"gh", "node", "npm", "yt-dlp"}:
            return f"/usr/bin/{name}"
        return None

    def fake_run(args, **_kwargs):
        if args[-1:] == ["--version"] and args[0].endswith("yt-dlp"):
            return subprocess.CompletedProcess(
                args, 0, stdout="2026.07.04\n", stderr=""
            )
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(shutil, "which", fake_which)
    monkeypatch.setattr(subprocess, "run", fake_run)

    cli._install_system_deps()

    assert victim.read_text(encoding="utf-8") == "# keep unchanged\n"
    assert config_path.is_symlink()
    assert "Could not configure yt-dlp JS runtime" in capsys.readouterr().out


def test_safe_install_with_proxy_makes_no_persistent_writes(
    isolated_home, monkeypatch, capsys
):
    observed_configs = []
    skill_calls = []

    monkeypatch.setattr(cli, "_install_system_deps_safe", lambda: None)
    monkeypatch.setattr(
        "open_web_intel.doctor.check_all",
        lambda config: observed_configs.append(config) or {},
    )
    monkeypatch.setattr(
        "open_web_intel.doctor.format_report",
        lambda _results: "report",
    )
    monkeypatch.setattr(
        cli,
        "_install_skill",
        lambda: skill_calls.append("installed"),
    )

    cli._cmd_install(
        Namespace(
            env="local",
            proxy="http://user:pass@proxy.example:8080",
            system=False,
            safe=True,
            dry_run=False,
            channels="",
        )
    )

    assert len(observed_configs) == 1
    assert observed_configs[0].read_only is True
    assert skill_calls == []
    assert not (isolated_home / ".open-web-intel").exists()
    output = capsys.readouterr().out
    assert "SAFE MODE" in output
    assert "Would save network proxy" in output


def test_install_is_safe_by_default(isolated_home, monkeypatch, capsys):
    """Plain install checks readiness without modifying the host."""
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(
        cli,
        "_install_system_deps",
        lambda: pytest.fail("default install must not modify system dependencies"),
    )
    monkeypatch.setattr(
        cli,
        "_install_skill",
        lambda: pytest.fail("default install must not register agent skills"),
    )
    monkeypatch.setattr("open_web_intel.doctor.check_all", lambda _config: {})
    monkeypatch.setattr(
        "open_web_intel.doctor.format_report",
        lambda _results: "report",
    )
    monkeypatch.setattr(
        cli.sys,
        "argv",
        ["open-web-intel", "install", "--env", "local"],
    )

    cli.main()

    assert not (isolated_home / ".open-web-intel").exists()
    output = capsys.readouterr().out
    assert "SAFE MODE" in output
    assert "No changes were made" in output


def test_install_system_flag_explicitly_enables_writes(
    isolated_home, monkeypatch, capsys
):
    """The legacy write path remains available only through --system."""
    calls = []
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(
        cli,
        "_install_system_deps",
        lambda: calls.append("system-deps"),
    )
    monkeypatch.setattr(
        cli,
        "_install_skill",
        lambda: calls.append("skill"),
    )
    monkeypatch.setattr("open_web_intel.doctor.check_all", lambda _config: {})
    monkeypatch.setattr(
        "open_web_intel.doctor.format_report",
        lambda _results: "report",
    )
    monkeypatch.setattr(
        cli.sys,
        "argv",
        ["open-web-intel", "install", "--env", "local", "--system"],
    )

    cli.main()

    assert calls == ["system-deps", "skill"]
    assert "Installation complete" in capsys.readouterr().out


def test_install_system_exits_nonzero_when_core_steps_fail(
    isolated_home, monkeypatch, capsys
):
    """Automation must not receive exit zero after failed core installation."""
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(cli, "_install_system_deps", lambda: False)
    monkeypatch.setattr(cli, "_install_skill", lambda: None)
    monkeypatch.setattr("open_web_intel.doctor.check_all", lambda _config: {})
    monkeypatch.setattr(
        "open_web_intel.doctor.format_report",
        lambda _results: "report",
    )
    monkeypatch.setattr(
        cli.sys,
        "argv",
        ["open-web-intel", "install", "--env", "local", "--system"],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 1
    output = capsys.readouterr().out
    assert "Installation incomplete" in output
    assert "Installation complete" not in output


def test_install_system_exits_nonzero_when_requested_channel_fails(
    isolated_home, monkeypatch, capsys
):
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(cli, "_install_system_deps", lambda: True)
    monkeypatch.setattr(cli, "_install_bili_deps", lambda: False)
    monkeypatch.setattr(cli, "_install_skill", lambda: True)
    monkeypatch.setattr("open_web_intel.doctor.check_all", lambda _config: {})
    monkeypatch.setattr(
        "open_web_intel.doctor.format_report",
        lambda _results: "report",
    )
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "open-web-intel",
            "install",
            "--env",
            "local",
            "--system",
            "--channels=bilibili",
        ],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 1
    assert "Installation incomplete" in capsys.readouterr().out


def test_install_system_exits_nonzero_when_skill_install_fails(
    isolated_home, monkeypatch, capsys
):
    monkeypatch.setattr(cli, "_configure_logging", lambda _verbose=False: None)
    monkeypatch.setattr(cli, "_install_system_deps", lambda: True)
    monkeypatch.setattr(cli, "_install_skill", lambda: False)
    monkeypatch.setattr("open_web_intel.doctor.check_all", lambda _config: {})
    monkeypatch.setattr(
        "open_web_intel.doctor.format_report",
        lambda _results: "report",
    )
    monkeypatch.setattr(
        cli.sys,
        "argv",
        ["open-web-intel", "install", "--env", "local", "--system"],
    )

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 1
    assert "Installation incomplete" in capsys.readouterr().out
