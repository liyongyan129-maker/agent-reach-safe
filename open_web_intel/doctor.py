# -*- coding: utf-8 -*-
"""Environment health checker driven by channel adapters.

Every channel knows how to check itself; the doctor only collects the results
and renders a report. It is the final trust boundary for channel output, so
every message — expected or unexpected — is scrubbed of embedded credentials
before it reaches JSON or text rendering.
"""

from typing import Dict

from rich.markup import escape

from open_web_intel.channels import get_all_channels
from open_web_intel.config import Config
from open_web_intel.utils.text import scrub_url_credentials


def check_all(config: Config) -> Dict[str, dict]:
    """Check every channel and return a status dict.

    A single misbehaving channel must never take the whole report down, so a
    per-channel exception degrades to ``status="error"``.
    """
    results = {}
    for channel in get_all_channels():
        try:
            status, message = channel.check(config)
            active = getattr(channel, "active_backend", None)
        except Exception as exc:  # noqa: BLE001 — the doctor must survive any channel
            status = "error"
            message = f"体检异常：{exc}"
            active = None
        # Doctor is the last output boundary: scrub credentials from both
        # expected channel messages and unexpected exceptions.
        message = scrub_url_credentials(message)
        results[channel.name] = {
            "status": status,
            "name": channel.description,
            "message": message,
            "tier": channel.tier,
            "backends": channel.backends,
            "active_backend": active,
        }
    return results


def _name_msg(result: dict, escape) -> str:
    """Render one channel line, showing the active backend when there is a choice."""
    text = f"[bold]{escape(result['name'])}[/bold] — {escape(result['message'])}"
    active = result.get("active_backend")
    if active and len(result.get("backends", [])) > 1:
        text += f" [dim]（当前后端：{escape(active)}）[/dim]"
    return text


def format_report(results: Dict[str, dict]) -> str:
    """Format results as a readable Rich-markup text report."""
    lines = [
        "[bold cyan]OpenWebIntel 状态[/bold cyan]",
        "[cyan]" + "=" * 40 + "[/cyan]",
        "图例：[green]✅[/green] 可用  [yellow][!][/yellow] 已装但需配置/登录  [red][X][/red] 未安装",
    ]

    ok_count = sum(1 for r in results.values() if r["status"] == "ok")
    total = len(results)

    # Tier 0 — ready out of the box.
    lines.append("")
    lines.append("[bold]✅ 装好即用：[/bold]")
    for key, result in results.items():
        if result["tier"] == 0:
            name_msg = _name_msg(result, escape)
            if result["status"] == "ok":
                lines.append(f"  [green]✅[/green] {name_msg}")
            elif result["status"] == "warn":
                lines.append(f"  [yellow][!][/yellow]  {name_msg}")
            elif result["status"] in ("off", "error"):
                lines.append(f"  [red][X][/red]  {name_msg}")

    # Optional tiers (1 = free key, 2 = manual setup) — only active ones.
    optional_active = {
        key: result
        for key, result in results.items()
        if result["tier"] in (1, 2) and result["status"] == "ok"
    }
    optional_inactive = {
        key: result
        for key, result in results.items()
        if result["tier"] in (1, 2) and result["status"] != "ok"
    }
    if optional_active:
        lines.append("")
        lines.append("[bold]可选渠道（已安装）：[/bold]")
        for key, result in optional_active.items():
            lines.append(f"  [green]✅[/green] {_name_msg(result, escape)}")

    lines.append("")
    status_color = (
        "green" if ok_count == total else ("yellow" if ok_count > 0 else "red")
    )
    lines.append(f"状态：[{status_color}]{ok_count}/{total}[/{status_color}] 个渠道可用")

    # Summarise inactive optional channels in one line instead of listing each.
    if optional_inactive:
        names = [result["name"] for result in optional_inactive.values()]
        lines.append(
            f"还有 {len(names)} 个可选渠道可以解锁（{'、'.join(names)}），"
            "告诉你的 Agent「帮我装 XXX」即可"
        )

    # Security check: config file permissions (Unix only).
    import stat
    import sys

    config_path = Config.CONFIG_DIR / "config.yaml"
    if config_path.exists() and sys.platform != "win32":
        try:
            mode = config_path.stat().st_mode
            if mode & (stat.S_IRGRP | stat.S_IROTH):
                lines.append("")
                lines.append(
                    "[bold red][!]  安全提示：config.yaml 权限过宽（其他用户可读）[/bold red]"
                )
                lines.append("   修复：chmod 600 ~/.open-web-intel/config.yaml")
        except OSError:
            pass

    return "\n".join(lines)
