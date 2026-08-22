# -*- coding: utf-8 -*-
"""
open_web_intel CLI — installer, doctor, and configuration tool.

Usage:
    open-web-intel install --env=auto
    open-web-intel doctor
    open-web-intel configure github-token
    open-web-intel setup
"""

import argparse
import json
import os
import sys
import time

from open_web_intel import __version__

#: GitHub repository used by check-update / watch. Change this before release.
_GITHUB_REPO = "liyongyan129-maker/open-web-intel-agent"
_MAX_CONFIGURE_VALUE_CHARS = 1024 * 1024
_SENSITIVE_CONFIG_KEYS = {
    "proxy",
    "github-token",
}


def _ensure_utf8_console():
    """Best-effort Windows console UTF-8 setup for CLI runtime only."""
    if sys.platform != "win32":
        return
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        import io

        if hasattr(sys.stdout, "buffer"):
            sys.stdout = io.TextIOWrapper(
                sys.stdout.buffer, encoding="utf-8", errors="replace"
            )
        if hasattr(sys.stderr, "buffer"):
            sys.stderr = io.TextIOWrapper(
                sys.stderr.buffer, encoding="utf-8", errors="replace"
            )
    except Exception:
        pass


def _configure_logging(verbose: bool = False):
    """Suppress loguru output unless --verbose is set."""
    from loguru import logger

    logger.remove()
    if verbose:
        logger.add(sys.stderr, level="INFO")


def main():
    _ensure_utf8_console()

    parser = argparse.ArgumentParser(
        prog="open-web-intel",
        description="Safe, local-first internet access for AI agents",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Show debug logs")
    parser.add_argument(
        "--version", action="version", version=f"OpenWebIntel v{__version__}"
    )
    sub = parser.add_subparsers(dest="command", help="Available commands")

    # ── setup ──
    sub.add_parser("setup", help="Interactive configuration wizard")

    # ── install ──
    p_install = sub.add_parser("install", help="One-shot installer with flags")
    p_install.add_argument(
        "--env",
        choices=["local", "server", "auto"],
        default="auto",
        help="Environment: local, server, or auto-detect",
    )
    p_install.add_argument(
        "--proxy",
        default="",
        help="Network proxy saved for agents to export as HTTP(S)_PROXY",
    )
    install_mode = p_install.add_mutually_exclusive_group()
    install_mode.add_argument(
        "--system",
        action="store_true",
        help="Explicitly allow system dependency, global tool, and skill installs",
    )
    install_mode.add_argument(
        "--safe",
        action="store_true",
        help="Safe check-only mode (default; retained for compatibility)",
    )
    p_install.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without making any changes",
    )
    p_install.add_argument(
        "--channels",
        default="",
        help="Comma-separated optional channels to install (bilibili, all)",
    )

    # ── configure ──
    p_conf = sub.add_parser("configure", help="Set a config value")
    p_conf.add_argument(
        "key",
        nargs="?",
        default=None,
        choices=["proxy", "github-token"],
        help="What to configure",
    )
    p_conf.add_argument("value", nargs="*", help="The value(s) to set")
    p_conf.add_argument(
        "--stdin",
        dest="read_stdin",
        action="store_true",
        help="Read the value from stdin instead of process arguments",
    )

    # ── doctor ──
    p_doctor = sub.add_parser("doctor", help="Check platform availability")
    p_doctor.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON instead of the text report",
    )

    # ── uninstall ──
    p_uninstall = sub.add_parser(
        "uninstall", help="Remove all open_web_intel config, tokens, and skill files"
    )
    p_uninstall.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be removed without making any changes",
    )
    p_uninstall.add_argument(
        "--keep-config",
        action="store_true",
        help="Remove skill files only, keep ~/.open-web-intel/ config and tokens",
    )

    # ── skill ──
    p_skill = sub.add_parser("skill", help="Manage agent skill registration")
    p_skill_group = p_skill.add_mutually_exclusive_group(required=True)
    p_skill_group.add_argument(
        "--install", action="store_true", help="Install SKILL.md to agent skill dirs"
    )
    p_skill_group.add_argument(
        "--uninstall", action="store_true", help="Remove SKILL.md from agent skill dirs"
    )

    # ── check-update / watch / version ──
    sub.add_parser("check-update", help="Check for new versions and changes")
    sub.add_parser("watch", help="Quick health check + update check (for scheduled tasks)")
    sub.add_parser("version", help="Show version")

    args = parser.parse_args()

    if args.command == "configure":
        if args.read_stdin and args.value:
            p_conf.error("--stdin cannot be combined with a positional value")
        if args.read_stdin and not args.key:
            p_conf.error("--stdin requires a configure key")

    _configure_logging(getattr(args, "verbose", False))

    if not args.command:
        parser.print_help()
        sys.exit(0)

    if args.command == "version":
        print(f"OpenWebIntel v{__version__}")
        sys.exit(0)

    if args.command == "doctor":
        _cmd_doctor(args)
    elif args.command == "check-update":
        _cmd_check_update()
    elif args.command == "watch":
        _cmd_watch()
    elif args.command == "setup":
        _cmd_setup()
    elif args.command == "install":
        _cmd_install(args)
    elif args.command == "configure":
        _cmd_configure(args)
    elif args.command == "uninstall":
        _cmd_uninstall(args)
    elif args.command == "skill":
        _cmd_skill(args)


# ── Command handlers ────────────────────────────────


def _cmd_install(args):
    """One-shot deterministic installer."""
    from open_web_intel.config import Config
    from open_web_intel.doctor import check_all, format_report

    safe_mode = getattr(args, "safe", False) or not getattr(args, "system", False)
    dry_run = args.dry_run

    # Only bilibili is an optional install; everything else is zero-config.
    CHANNEL_INSTALLERS = {
        "bilibili": _install_bili_deps,
    }
    supported_channels = set(CHANNEL_INSTALLERS)
    raw_channels = [
        channel.strip().lower()
        for channel in args.channels.split(",")
        if channel.strip()
    ]
    unknown_channels = set(raw_channels) - supported_channels - {"all"}
    if unknown_channels:
        supported = ", ".join(sorted(supported_channels | {"all"}))
        unknown = ", ".join(sorted(unknown_channels))
        print(
            f"open-web-intel install: error: unknown channel(s): {unknown}. "
            f"Supported: {supported}",
            file=sys.stderr,
        )
        raise SystemExit(2)

    requested_channels = (
        supported_channels if "all" in raw_channels else set(raw_channels)
    )

    config = Config(read_only=dry_run or safe_mode)
    print()
    print("OpenWebIntel Installer")
    print("=" * 40)

    if dry_run:
        print("DRY RUN — showing what would be done (no changes)")
        print()
    if safe_mode:
        print("SAFE MODE — skipping automatic system changes")
        print()

    env = args.env
    if env == "auto":
        env = _detect_environment()
    print(
        "Environment: Server/VPS (auto-detected)"
        if env == "server"
        else "Environment: Local computer (auto-detected)"
    )

    # Explicit proxy (optional, for restricted networks).
    if args.proxy:
        if dry_run or safe_mode:
            mode = "dry-run" if dry_run else "safe"
            print(f"[{mode}] Would save network proxy")
        else:
            config.set("proxy", args.proxy)
            print("✅ 代理已保存（Agent 访问受限网络时使用）")

    # ── Core system dependencies (gh + Node.js for yt-dlp) ──
    print()
    core_install_ok = True
    if dry_run:
        _install_system_deps_dryrun()
    elif safe_mode:
        _install_system_deps_safe()
    else:
        core_install_ok = _install_system_deps() is not False

    # ── Optional channel (bilibili) ──
    optional_install_ok = True
    if requested_channels:
        if dry_run:
            print()
            print(
                f"[dry-run] Would install optional channels: "
                f"{', '.join(sorted(requested_channels))}"
            )
        elif not safe_mode:
            print()
            print("Installing optional channels...")
            for channel_name in sorted(requested_channels):
                installer = CHANNEL_INSTALLERS.get(channel_name)
                if installer:
                    optional_install_ok = installer() is not False and optional_install_ok

    # ── Test channels ──
    if not dry_run:
        print()
        print("Testing channels...")
        results = check_all(config)
        ok = sum(1 for r in results.values() if r["status"] == "ok")
        total = len(results)

        print()
        print(format_report(results))
        print()

        if safe_mode:
            print(
                "Safe mode check complete. No changes were made. "
                f"{ok}/{total} channels active."
            )
        else:
            skill_install_ok = _install_skill() is not False
            install_ok = core_install_ok and optional_install_ok and skill_install_ok

            if install_ok:
                print(f"Installation complete. {ok}/{total} channels active.")
            else:
                print(
                    "Installation incomplete: one or more requested "
                    f"steps failed. {ok}/{total} channels active."
                )

            if not install_ok:
                raise SystemExit(1)
    else:
        print()
        print("Dry run complete. No changes were made.")


def _install_skill(force: bool = True):
    """Install open_web_intel as an agent skill for supported agent clients."""
    import importlib.resources
    import shutil

    def _is_english_locale(value: str) -> bool:
        normalized = value.strip().lower()
        return normalized.startswith("en") or normalized.startswith("english")

    def _skill_resource_name() -> str:
        locale_candidates = (
            os.environ.get("OPEN_WEB_INTEL_LANG", ""),
            os.environ.get("LC_ALL", ""),
            os.environ.get("LC_MESSAGES", ""),
            os.environ.get("LANG", ""),
        )
        if any(_is_english_locale(candidate) for candidate in locale_candidates):
            return "SKILL_en.md"
        return "SKILL.md"

    def _read_skill_markdown(skill_pkg):
        resource_name = _skill_resource_name()
        try:
            return skill_pkg.joinpath(resource_name).read_text(encoding="utf-8")
        except FileNotFoundError:
            return skill_pkg.joinpath("SKILL.md").read_text(encoding="utf-8")

    def _copy_skill_dir(target: str) -> str | None:
        try:
            if not force and os.path.exists(os.path.join(target, "SKILL.md")):
                return "preserved"

            if os.path.islink(target):
                os.unlink(target)
            elif os.path.exists(target):
                shutil.rmtree(target)
            os.makedirs(target, exist_ok=True)

            try:
                skill_pkg = importlib.resources.files("open_web_intel").joinpath("skill")
                skill_md = _read_skill_markdown(skill_pkg)
            except Exception:
                from pathlib import Path

                skill_pkg = Path(__file__).resolve().parent / "skill"
                skill_md = _read_skill_markdown(skill_pkg)

            with open(os.path.join(target, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write(skill_md)

            refs_pkg = skill_pkg.joinpath("references")
            refs_target = os.path.join(target, "references")
            os.makedirs(refs_target, exist_ok=True)
            for ref_file in refs_pkg.iterdir():
                name = (
                    ref_file.name
                    if hasattr(ref_file, "name")
                    else str(ref_file).split("/")[-1]
                )
                if name.endswith(".md"):
                    content = (
                        ref_file.read_text(encoding="utf-8")
                        if hasattr(ref_file, "read_text")
                        else ref_file.read_text()
                    )
                    with open(os.path.join(refs_target, name), "w", encoding="utf-8") as f:
                        f.write(content)
            return "installed"
        except Exception as e:
            print(f"  Warning: Could not install skill: {e}")
            return None

    skill_dirs = [
        (os.path.expanduser("~/.agents/skills"), "Agent"),
        (os.path.expanduser("~/.config/opencode/skills"), "OpenCode"),
        (os.path.expanduser("~/.openclaw/skills"), "OpenClaw"),
        (os.path.expanduser("~/.claude/skills"), "Claude Code"),
    ]

    openclaw_home = os.environ.get("OPENCLAW_HOME")
    if openclaw_home:
        skill_dirs.insert(
            0,
            (os.path.join(openclaw_home, ".openclaw", "skills"), "OpenClaw"),
        )

    installed = False
    for skill_dir, platform_name in skill_dirs:
        if os.path.isdir(skill_dir):
            target = os.path.join(skill_dir, "open-web-intel")
            status = _copy_skill_dir(target)
            if status:
                if status == "preserved":
                    print(
                        f"Skill already installed for {platform_name}, "
                        f"preserving existing files: {target}"
                    )
                else:
                    print(f"Skill installed for {platform_name}: {target}")
                installed = True

    if not installed:
        target = os.path.expanduser("~/.agents/skills/open-web-intel")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        status = _copy_skill_dir(target)
        if status == "preserved":
            print(f"Skill already installed, preserving existing files: {target}")
        elif status == "installed":
            print(f"Skill installed: {target}")
            installed = True
        else:
            print("  -- Could not install agent skill (optional)")
            print(
                "  -- Tip: install OpenCode, OpenClaw, Claude Code, "
                "or create ~/.agents/skills/ manually"
            )
    return installed


def _uninstall_skill():
    """Remove SKILL.md from all known agent skill directories."""
    import shutil

    skill_dirs = [
        ("~/.config/opencode/skills/open-web-intel", "OpenCode"),
        ("~/.openclaw/skills/open-web-intel", "OpenClaw"),
        ("~/.claude/skills/open-web-intel", "Claude Code"),
        ("~/.agents/skills/open-web-intel", "Agent"),
    ]

    openclaw_home = os.environ.get("OPENCLAW_HOME")
    if openclaw_home:
        skill_dirs.insert(
            0,
            (os.path.join(openclaw_home, ".openclaw", "skills", "open-web-intel"), "OpenClaw"),
        )

    removed = False
    for skill_path_template, platform_name in skill_dirs:
        skill_path = os.path.expanduser(skill_path_template)
        if os.path.isdir(skill_path):
            try:
                if os.path.islink(skill_path):
                    os.unlink(skill_path)
                else:
                    shutil.rmtree(skill_path)
                print(f"  Removed {platform_name} skill: {skill_path}")
                removed = True
            except Exception as e:
                print(f"  Could not remove {skill_path}: {e}")

    if not removed:
        print("  No skill installations found.")


def _cmd_skill(args):
    """Manage agent skill registration."""
    if args.install:
        if not _install_skill():
            raise SystemExit(1)
    elif args.uninstall:
        _uninstall_skill()


def _install_system_deps():
    """Install core system dependencies via the existing OS package manager."""
    import platform
    import shutil
    import subprocess

    print("Checking system dependencies...")

    gh_installed = bool(shutil.which("gh"))
    node_installed = bool(shutil.which("node") and shutil.which("npm"))

    if gh_installed:
        print("  ✅ gh CLI already installed")
    if node_installed:
        print("  ✅ Node.js already installed")

    missing_labels = []
    if not gh_installed:
        missing_labels.append("gh CLI")
    if not node_installed:
        missing_labels.append("Node.js")
    system_install_ok = not missing_labels

    os_type = platform.system().lower()
    if missing_labels and os_type == "linux":
        apt_get = shutil.which("apt-get")
        if not apt_get:
            system_install_ok = False
            print(
                f"  [!]  Missing system dependencies: {', '.join(missing_labels)}. "
                "apt-get is not available; install them manually."
            )
        else:
            packages = []
            if not gh_installed:
                packages.append("gh")
            if not node_installed:
                packages.extend(("nodejs", "npm"))
            print(f"  Installing {', '.join(missing_labels)} with apt-get...")
            try:
                update_result = subprocess.run(
                    [apt_get, "update", "-qq"],
                    capture_output=True,
                    timeout=120,
                )
                if update_result.returncode != 0:
                    system_install_ok = False
                    print("  [!]  apt-get update failed; no packages were installed.")
                else:
                    install_result = subprocess.run(
                        [apt_get, "install", "-y", "-qq", *packages],
                        capture_output=True,
                        timeout=180,
                    )
                    if install_result.returncode == 0:
                        system_install_ok = True
                        print(
                            f"  ✅ Installed with apt-get: {', '.join(missing_labels)}"
                        )
                    else:
                        system_install_ok = False
                        print(
                            f"  [!]  apt-get install failed for: {', '.join(missing_labels)}"
                        )
            except (OSError, subprocess.TimeoutExpired):
                system_install_ok = False
                print(f"  [!]  apt-get failed for: {', '.join(missing_labels)}")
    elif missing_labels and os_type == "darwin":
        brew = shutil.which("brew")
        if not brew:
            system_install_ok = False
            print(
                f"  [!]  Missing system dependencies: {', '.join(missing_labels)}. "
                "Homebrew is not available; install them manually."
            )
        else:
            system_install_ok = True
            brew_packages = []
            if not gh_installed:
                brew_packages.append(("gh", "gh CLI"))
            if not node_installed:
                brew_packages.append(("node", "Node.js"))
            for package, label in brew_packages:
                print(f"  Installing {label} with Homebrew...")
                try:
                    result = subprocess.run(
                        [brew, "install", package],
                        capture_output=True,
                        timeout=180,
                    )
                    if result.returncode == 0:
                        print(f"  ✅ {label} installed")
                    else:
                        system_install_ok = False
                        print(f"  [!]  {label} install failed")
                except (OSError, subprocess.TimeoutExpired):
                    system_install_ok = False
                    print(f"  [!]  {label} install failed")
    elif missing_labels:
        system_install_ok = False
        print(
            f"  [!]  Missing system dependencies: {', '.join(missing_labels)}. "
            "Install them manually."
        )

    # ── yt-dlp JS runtime config (YouTube requires an external JS runtime) ──
    if shutil.which("deno"):
        print("  ✅ yt-dlp can use the installed Deno JS runtime")
    elif shutil.which("node"):
        from open_web_intel.channels.youtube import (
            _JS_RUNTIMES_SUPPORTED_FROM,
            _parse_ytdlp_version,
        )
        from open_web_intel.utils.paths import (
            PrivatePathError,
            atomic_write_private_text,
            get_ytdlp_config_path,
            read_small_text_no_follow,
        )

        ytdlp_cmd = shutil.which("yt-dlp")
        installed_version = None
        if ytdlp_cmd:
            try:
                version_result = subprocess.run(
                    [ytdlp_cmd, "--version"],
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                )
                if version_result.returncode == 0:
                    installed_version = _parse_ytdlp_version(
                        version_result.stdout.strip()
                    )
            except (OSError, subprocess.TimeoutExpired):
                installed_version = None

        if (
            installed_version is None
            or installed_version < _JS_RUNTIMES_SUPPORTED_FROM
        ):
            print(
                "  -- 未写入 yt-dlp JS runtime 配置：yt-dlp 缺失、过旧或"
                '版本无法确认。先升级：python -m pip install -U "yt-dlp[default]"'
            )
        else:
            ytdlp_config = get_ytdlp_config_path()
            try:
                existing_config = read_small_text_no_follow(
                    ytdlp_config, max_bytes=1024 * 1024
                )
                if existing_config is not None and "--js-runtimes" in existing_config:
                    print("  ✅ yt-dlp JS runtime already configured")
                else:
                    existing_config = existing_config or ""
                    separator = (
                        ""
                        if not existing_config or existing_config.endswith(("\n", "\r"))
                        else "\n"
                    )
                    atomic_write_private_text(
                        ytdlp_config,
                        existing_config + separator + "--js-runtimes node\n",
                    )
                    print(
                        "  ✅ yt-dlp configured to use Node.js as JS runtime (YouTube)"
                    )
            except (OSError, UnicodeError, ValueError, PrivatePathError):
                print("  -- Could not configure yt-dlp JS runtime (YouTube may not work)")

    return system_install_ok


def _install_bili_deps():
    """Install bili-cli for Bilibili hot/rank/search."""
    import shutil
    import subprocess

    print("Setting up Bilibili (bili-cli)...")
    if shutil.which("bili"):
        print("  ✅ bili-cli already installed")
        return True
    for tool, args in [
        ("pipx", ["install", "bilibili-cli"]),
        ("uv", ["tool", "install", "bilibili-cli"]),
    ]:
        tool_cmd = shutil.which(tool)
        if tool_cmd:
            try:
                result = subprocess.run(
                    [tool_cmd, *args],
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                )
                if result.returncode == 0 and shutil.which("bili"):
                    print("  ✅ bili-cli installed")
                    return True
            except (OSError, subprocess.TimeoutExpired):
                pass
    print("  [!]  bili-cli install failed. Run: pipx install bilibili-cli")
    return False


def _install_system_deps_safe():
    """Safe mode: check what's installed, print instructions for what's missing."""
    import shutil

    print("Checking system dependencies (safe mode — no auto-install)...")

    deps = [
        ("gh", ["gh"], "GitHub CLI", "https://cli.github.com — or: apt install gh / brew install gh"),
        ("node", ["node", "npm"], "Node.js", "https://nodejs.org — or: apt install nodejs npm"),
    ]

    missing = []
    for name, binaries, label, install_hint in deps:
        found = all(shutil.which(b) for b in binaries)
        if found:
            print(f"  ✅ {label} already installed")
        else:
            print(f"  -- {label} not found")
            missing.append((label, install_hint))

    if missing:
        print()
        print("  To install missing dependencies manually:")
        for label, hint in missing:
            print(f"    {label}: {hint}")
    else:
        print("  All system dependencies are installed!")


def _install_system_deps_dryrun():
    """Dry-run: just show what would be checked/installed."""
    import shutil

    print("[dry-run] System dependency check:")

    checks = [
        ("gh CLI", ["gh"], "apt-get install gh / brew install gh"),
        ("Node.js", ["node", "npm"], "apt-get install nodejs npm / brew install node"),
    ]

    for label, binaries, method in checks:
        found = all(shutil.which(b) for b in binaries)
        if found:
            print(f"  ✅ {label}: already installed, skip")
        else:
            print(f"  {label}: would install via: {method}")


def _detect_environment():
    """Auto-detect if running on a local computer or a server."""
    indicators = 0

    if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_CLIENT"):
        indicators += 2
    if os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv"):
        indicators += 2
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        indicators += 1
    for cloud_file in ["/sys/hypervisor/uuid", "/sys/class/dmi/id/product_name"]:
        if os.path.exists(cloud_file):
            try:
                with open(cloud_file) as f:
                    content = f.read().lower()
                if any(
                    x in content
                    for x in [
                        "amazon", "google", "microsoft", "digitalocean",
                        "linode", "vultr", "hetzner",
                    ]
                ):
                    indicators += 2
            except Exception:
                pass
    try:
        import subprocess

        result = subprocess.run(
            ["systemd-detect-virt"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
        )
        if result.returncode == 0 and result.stdout.strip() != "none":
            indicators += 1
    except Exception:
        pass

    return "server" if indicators >= 2 else "local"


def _read_configure_value(args) -> str:
    """Read one configure value without echoing secrets by default."""
    values = getattr(args, "value", None) or []
    if getattr(args, "read_stdin", False):
        try:
            value = sys.stdin.read(_MAX_CONFIGURE_VALUE_CHARS + 1)
        except OSError:
            print("Could not read configure value from stdin", file=sys.stderr)
            raise SystemExit(1) from None
        if len(value) > _MAX_CONFIGURE_VALUE_CHARS:
            print("Configure value exceeds the 1 MiB safety limit", file=sys.stderr)
            raise SystemExit(1)
        return value.rstrip("\r\n")

    if values:
        if getattr(args, "key", None) in _SENSITIVE_CONFIG_KEYS:
            print(
                "Warning: positional secrets are deprecated because shell history "
                "and process listings may expose them; omit the value for a hidden "
                "prompt or use --stdin.",
                file=sys.stderr,
            )
        return " ".join(values)

    try:
        interactive = bool(sys.stdin.isatty())
    except (AttributeError, OSError):
        interactive = False
    if not interactive:
        return ""

    import getpass

    try:
        return getpass.getpass(f"Value for {args.key}: ")
    except (EOFError, KeyboardInterrupt):
        print("Configure input cancelled", file=sys.stderr)
        raise SystemExit(1) from None


def _cmd_configure(args):
    """Set a config value."""
    from open_web_intel.config import Config

    config = Config()

    if not args.key:
        print("Usage: open-web-intel configure <key> [--stdin]")
        print("   Omit the value to enter it through a hidden prompt.")
        return

    value = _read_configure_value(args)
    if not value:
        print(f"Missing value for {args.key}")
        raise SystemExit(1)

    if args.key == "proxy":
        config.set("proxy", value)
        print("✅ 代理已保存（供 Agent 在受限网络下设置 HTTP_PROXY/HTTPS_PROXY）")
    elif args.key == "github-token":
        config.set("github_token", value)
        print("✅ GitHub token configured!")


def _cmd_uninstall(args):
    """Remove all open_web_intel config, tokens, and skill files."""
    import shutil

    from open_web_intel.utils.paths import home_dir

    dry_run = args.dry_run
    keep_config = args.keep_config

    print()
    print("OpenWebIntel Uninstaller")
    print("=" * 40)

    if dry_run:
        print("DRY RUN — showing what would be removed (no changes)")
        print()

    removed_any = False

    # ── 1. Config directory (~/.open-web-intel/) ──
    config_dir = home_dir() / ".open-web-intel"
    if not keep_config:
        if os.path.isdir(config_dir):
            if dry_run:
                print(f"[dry-run] Would remove config directory: {config_dir}")
                print("          (contains config.yaml with tokens/API keys)")
            else:
                try:
                    shutil.rmtree(config_dir)
                    print(f"  Removed config directory: {config_dir}")
                    removed_any = True
                except Exception as e:
                    print(f"  Could not remove {config_dir}: {e}")
        else:
            print(f"  Config directory not found (already clean): {config_dir}")
    else:
        print(f"  Skipping config directory (--keep-config): {config_dir}")

    # ── 2. Skill files ──
    skill_dirs = [
        ("~/.config/opencode/skills/open-web-intel", "OpenCode"),
        ("~/.openclaw/skills/open-web-intel", "OpenClaw"),
        ("~/.claude/skills/open-web-intel", "Claude Code"),
        ("~/.agents/skills/open-web-intel", "Agent"),
    ]

    for skill_path_template, platform_name in skill_dirs:
        skill_path = os.path.expanduser(skill_path_template)
        if os.path.isdir(skill_path):
            if dry_run:
                print(f"[dry-run] Would remove {platform_name} skill: {skill_path}")
            else:
                try:
                    if os.path.islink(skill_path):
                        os.unlink(skill_path)
                    else:
                        shutil.rmtree(skill_path)
                    print(f"  Removed {platform_name} skill: {skill_path}")
                    removed_any = True
                except Exception as e:
                    print(f"  Could not remove {skill_path}: {e}")

    print()
    if dry_run:
        print("Dry run complete. No changes were made.")
    else:
        print(
            "OpenWebIntel data removed."
            if removed_any
            else "Nothing to remove — already clean."
        )

    print()
    print("Optional: remove the open_web_intel Python package itself:")
    print("  pip uninstall open-web-intel")
    print()
    print("Optional: remove tools installed by open_web_intel:")
    print("  pipx uninstall bilibili-cli")


def _cmd_doctor(args=None):
    from open_web_intel.config import Config
    from open_web_intel.doctor import check_all, format_report

    config = Config(read_only=True)
    results = check_all(config)

    if args is not None and getattr(args, "json", False):
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    report = format_report(results)
    try:
        from rich import print as rich_print
    except ImportError:
        print(report)
    else:
        rich_print(report)


def _cmd_setup():
    import getpass

    from open_web_intel.config import Config

    config = Config()
    print()
    print("OpenWebIntel Setup")
    print("=" * 40)
    print()

    print("【可选】GitHub Token — 提高 API 限额")
    print("  无 token: 60 次/小时 | 有 token: 5000 次/小时")
    print("  获取: https://github.com/settings/tokens (无需任何权限)")
    current = config.get("github_token")
    if current:
        print("  当前状态: ✅ 已配置")
    else:
        key = getpass.getpass("  GITHUB_TOKEN (回车跳过): ").strip()
        if key:
            config.set("github_token", key)
            print("  ✅ GitHub API 已提升至 5000 次/小时！")
        else:
            print("  跳过。公开 API 也能用")
    print()

    print("=" * 40)
    print(f"✅ 配置已保存到 {config.config_path}")
    print("运行 open-web-intel doctor 查看完整状态")
    print()


# ── Update checking ────────────────────────────────


def _classify_update_error(exc):
    """Classify update-check errors for user-friendly diagnostics."""
    import requests

    if isinstance(exc, requests.exceptions.Timeout):
        return "timeout"
    if isinstance(exc, requests.exceptions.ConnectionError):
        msg = str(exc).lower()
        dns_markers = [
            "name or service not known",
            "temporary failure in name resolution",
            "nodename nor servname",
            "getaddrinfo failed",
            "name resolution",
            "dns",
        ]
        if any(marker in msg for marker in dns_markers):
            return "dns"
        return "connection"
    if isinstance(exc, requests.exceptions.HTTPError):
        return "http"
    return "unknown"


def _update_error_text(kind):
    """Map internal error kinds to user-facing text."""
    mapping = {
        "timeout": "网络超时",
        "dns": "DNS 解析失败",
        "rate_limit": "GitHub API 速率限制",
        "connection": "网络连接失败",
        "server_error": "GitHub 服务暂时不可用",
        "http": "HTTP 请求失败",
        "unknown": "未知网络错误",
    }
    return mapping.get(kind, "请求失败")


def _classify_github_response_error(resp):
    """Classify non-200 GitHub responses that merit special handling."""
    if resp is None:
        return "unknown"
    if resp.status_code == 429:
        return "rate_limit"
    if resp.status_code == 403:
        remaining = resp.headers.get("X-RateLimit-Remaining", "")
        if remaining == "0":
            return "rate_limit"
        try:
            message = resp.json().get("message", "").lower()
            if "rate limit" in message:
                return "rate_limit"
        except Exception:
            pass
    if 500 <= resp.status_code < 600:
        return "server_error"
    return None


def _github_get_with_retry(url, timeout=10, retries=3, sleeper=time.sleep):
    """GET the GitHub API with retry/backoff and basic error classification."""
    import requests

    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, timeout=timeout)
        except requests.exceptions.RequestException as exc:
            if attempt >= retries:
                return None, _classify_update_error(exc), attempt
            sleeper(2 ** (attempt - 1))
            continue

        err_kind = _classify_github_response_error(resp)
        if err_kind in ("rate_limit", "server_error"):
            if attempt >= retries:
                return None, err_kind, attempt
            delay = 2 ** (attempt - 1)
            retry_after = resp.headers.get("Retry-After")
            if err_kind == "rate_limit" and retry_after:
                try:
                    delay = max(delay, float(retry_after))
                except Exception:
                    pass
            sleeper(delay)
            continue

        return resp, None, attempt

    return None, "unknown", retries


_UPDATE_INSTRUCTIONS = (
    "更新方式（推荐，复制这句话给你的 AI Agent，会完整更新本体+上游工具+skill）：\n"
    f"  帮我更新 OpenWebIntel：https://raw.githubusercontent.com/{_GITHUB_REPO}/main/docs/update.md\n"
    "仅更新本体（不含上游工具和 skill）：\n"
    f"  pip install --upgrade https://github.com/{_GITHUB_REPO}/archive/main.zip"
)


def _is_newer_version(remote: str, local: str) -> bool:
    """True if remote is strictly newer than local (semantic compare)."""

    def parse(v):
        try:
            return tuple(int(x) for x in v.strip().split("."))
        except ValueError:
            return None

    remote_version, local_version = parse(remote), parse(local)
    if remote_version is None or local_version is None:
        return remote != local
    return remote_version > local_version


def _cmd_check_update():
    """Check for newer versions on GitHub."""
    release_url = f"https://api.github.com/repos/{_GITHUB_REPO}/releases/latest"
    commit_url = f"https://api.github.com/repos/{_GITHUB_REPO}/commits/main"

    print(f"当前版本: v{__version__}")
    resp, err, attempts = _github_get_with_retry(release_url, timeout=10, retries=3)
    if err:
        print(f"[!] 无法检查更新（{_update_error_text(err)}，已重试 {attempts} 次）")
        return "error"

    if resp.status_code == 200:
        data = resp.json()
        latest = data.get("tag_name", "").lstrip("v")
        body = data.get("body", "")

        if latest and _is_newer_version(latest, __version__):
            print(f"最新版本: v{latest} ← 有更新！")
            if body:
                print()
                print("更新内容：")
                for line in body.strip().split("\n")[:20]:
                    print(f"  {line}")
            print()
            print(_UPDATE_INSTRUCTIONS)
            return "update_available"
        print("✅ 已是最新版本")
        return "up_to_date"

    release_err = _classify_github_response_error(resp)
    if release_err == "rate_limit":
        print("[!] 无法检查更新（GitHub API 速率限制，请稍后重试）")
        return "error"

    resp2, err2, attempts2 = _github_get_with_retry(commit_url, timeout=10, retries=2)
    if err2:
        print(
            f"[!] 无法检查更新（{_update_error_text(err2)}，"
            f"已重试 {attempts + attempts2} 次）"
        )
        return "error"
    if resp2.status_code == 200:
        commit = resp2.json()
        sha = commit.get("sha", "")[:7]
        msg = commit.get("commit", {}).get("message", "").split("\n")[0]
        date = commit.get("commit", {}).get("committer", {}).get("date", "")[:10]
        print(f"最新提交: {sha} ({date}) {msg}")
        print()
        print(_UPDATE_INSTRUCTIONS)
        return "unknown"

    commit_err = _classify_github_response_error(resp2)
    if commit_err == "rate_limit":
        print("[!] 无法检查更新（GitHub API 速率限制，请稍后重试）")
        return "error"

    print(f"[!] 无法检查更新（GitHub 返回 {resp2.status_code}）")
    return "error"


def _cmd_watch():
    """Quick health check + update check, designed for scheduled tasks."""
    from open_web_intel.config import Config
    from open_web_intel.doctor import check_all

    config = Config(read_only=True)
    issues = []

    results = check_all(config)
    ok = sum(1 for r in results.values() if r["status"] == "ok")
    total = len(results)

    for key, r in results.items():
        if r["status"] in ("off", "error"):
            issues.append(f"[X] {r['name']}：{r['message']}")
        elif r["status"] == "warn":
            issues.append(f"[!] {r['name']}：{r['message']}")

    update_available = False
    new_version = ""
    release_body = ""
    resp, err, _attempts = _github_get_with_retry(
        f"https://api.github.com/repos/{_GITHUB_REPO}/releases/latest",
        timeout=10,
        retries=2,
    )
    if not err and resp and resp.status_code == 200:
        data = resp.json()
        latest = data.get("tag_name", "").lstrip("v")
        if latest and _is_newer_version(latest, __version__):
            update_available = True
            new_version = latest
            release_body = data.get("body", "")

    if not issues and not update_available:
        print(f"OpenWebIntel: 全部正常 ({ok}/{total} 渠道可用，v{__version__} 已是最新)")
        return

    print("OpenWebIntel 监控报告")
    print("=" * 40)
    print(f"版本: v{__version__}  |  渠道: {ok}/{total}")

    if issues:
        print()
        for issue in issues:
            print(f"  {issue}")

    if update_available:
        print()
        print(f"新版本可用: v{new_version}")
        if release_body:
            for line in release_body.strip().split("\n")[:10]:
                print(f"    {line}")
        print("  更新（一句话发给 Agent 即可完整更新）：")
        print(f"    帮我更新 OpenWebIntel：https://raw.githubusercontent.com/{_GITHUB_REPO}/main/docs/update.md")


if __name__ == "__main__":
    main()
