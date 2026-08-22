# -*- coding: utf-8 -*-
"""Channel registry — every supported source, used by the doctor."""

from typing import List, Optional

from .base import Channel
from .bilibili import BilibiliChannel
from .github import GitHubChannel
from .rss import RSSChannel
from .v2ex import V2EXChannel
from .web import WebChannel
from .youtube import YouTubeChannel

ALL_CHANNELS: List[Channel] = [
    GitHubChannel(),
    YouTubeChannel(),
    BilibiliChannel(),
    V2EXChannel(),
    RSSChannel(),
    WebChannel(),
]


def get_channel(name: str) -> Optional[Channel]:
    """Return the channel registered under *name*, or None."""
    for channel in ALL_CHANNELS:
        if channel.name == name:
            return channel
    return None


def get_all_channels() -> List[Channel]:
    """Return every registered channel."""
    return ALL_CHANNELS


__all__ = [
    "Channel",
    "ALL_CHANNELS",
    "get_channel",
    "get_all_channels",
]
