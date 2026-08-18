# -*- coding: utf-8 -*-
"""RSS — check that feedparser is importable and healthy."""

from .base import Channel

_FEED_HINTS = ("/feed", "/rss", ".xml", "atom")


class RSSChannel(Channel):
    name = "rss"
    description = "RSS/Atom 订阅源"
    backends = ["feedparser"]
    tier = 0

    def can_handle(self, url: str) -> bool:
        lowered = url.lower()
        return any(hint in lowered for hint in _FEED_HINTS)

    def check(self, config=None):
        try:
            import feedparser  # noqa: F401
        except ImportError:
            self.active_backend = None
            return "off", "feedparser 未安装。安装：pip install feedparser"
        except Exception as exc:  # imported but crashed → broken install
            self.active_backend = None
            return "error", (
                f"feedparser 导入失败：{exc}\n"
                "修复：pip install --force-reinstall feedparser"
            )
        self.active_backend = self.backends[0]
        return "ok", "可读取 RSS/Atom 源"
