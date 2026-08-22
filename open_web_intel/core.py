# -*- coding: utf-8 -*-
"""open_web_intel — installer, doctor, and configuration tool.

This package installs and health-checks upstream tools that give AI agents
read access to public internet content. After installation the agent calls the
upstream tools directly (yt-dlp, gh, feedparser, ...) — no wrapper layer.

Usage::

    from open_web_intel.doctor import check_all, format_report
    from open_web_intel.config import Config

    config = Config()
    results = check_all(config)
    print(format_report(results))
"""

from typing import Dict, Optional

from open_web_intel.config import Config


class OpenWebIntel:
    """Safe, local-first internet access for AI agents.

    This class exposes health-check functionality. For actual reading and
    searching, agents use the upstream tools directly (see SKILL.md).
    """

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()

    def doctor(self) -> Dict[str, dict]:
        """Check every channel and return a status dict."""
        from open_web_intel.doctor import check_all

        return check_all(self.config)

    def doctor_report(self) -> str:
        """Return a formatted health report."""
        from open_web_intel.doctor import check_all, format_report

        return format_report(check_all(self.config))
