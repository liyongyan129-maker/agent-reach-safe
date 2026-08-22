# -*- coding: utf-8 -*-
"""V2EX — public API channel for topics, nodes, users, and replies."""

import json
import shutil
import ssl
import subprocess
import urllib.request
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from open_web_intel.utils.process import utf8_subprocess_env
from open_web_intel.utils.text import scrub_url_credentials

from .base import Channel

_UA = "open-web-intel/1.0"
_TIMEOUT = 10
_MAX_RESPONSE_BYTES = 1024 * 1024
_API_BASE = "https://www.v2ex.com"


def _v2ex_url(path: str, **params: Any) -> str:
    """Build a V2EX URL without letting caller values alter its query."""
    return f"{_API_BASE}{path}?{urlencode(params)}"


def _validate_api_url(url: str) -> None:
    """Allow only the public V2EX HTTPS JSON API."""
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("invalid V2EX API URL") from exc
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").lower() not in {"v2ex.com", "www.v2ex.com"}
        or port not in {None, 443}
        or parsed.username is not None
        or parsed.password is not None
        or not parsed.path.startswith("/api/")
    ):
        raise ValueError("only the V2EX HTTPS API is allowed")


def _get_json_with_urllib(url: str) -> Any:
    """Fetch JSON with Python's standard HTTP stack."""
    _validate_api_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        raw = resp.read(_MAX_RESPONSE_BYTES + 1)
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise ValueError("V2EX API response exceeds the 1 MiB safety limit")
    return json.loads(raw.decode("utf-8"))


def _is_unexpected_tls_eof(error: BaseException) -> bool:
    """Return whether an exception chain contains the retryable TLS EOF."""
    pending: list[BaseException] = [error]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, ssl.SSLError) and not isinstance(
            current, ssl.SSLCertVerificationError
        ):
            text = str(current).casefold()
            if (
                "unexpected_eof_while_reading" in text
                or "eof occurred in violation of protocol" in text
            ):
                return True
        for nested in (
            getattr(current, "reason", None),
            current.__cause__,
            current.__context__,
        ):
            if isinstance(nested, BaseException):
                pending.append(nested)
    return False


def _get_json_with_curl(url: str) -> Any:
    """Fetch bounded JSON with the OS curl TLS stack."""
    _validate_api_url(url)
    curl = shutil.which("curl")
    if not curl:
        raise RuntimeError("curl is unavailable for the V2EX TLS fallback")

    command = [
        curl,
        "--fail",
        "--silent",
        "--show-error",
        "--proto",
        "=https",
        "--connect-timeout",
        "5",
        "--max-time",
        str(_TIMEOUT),
        "--max-filesize",
        str(_MAX_RESPONSE_BYTES),
        "--header",
        f"User-Agent: {_UA}",
        "--url",
        url,
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TIMEOUT + 2,
            env=utf8_subprocess_env(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("curl could not complete the V2EX TLS fallback") from exc
    if result.returncode != 0:
        raise RuntimeError("curl could not complete the V2EX TLS fallback")
    if len(result.stdout.encode("utf-8")) > _MAX_RESPONSE_BYTES:
        raise ValueError("V2EX API response exceeds the 1 MiB safety limit")
    return json.loads(result.stdout)


def _get_json(url: str) -> Any:
    """Fetch JSON, retrying only Python's known TLS EOF via native curl."""
    try:
        return _get_json_with_urllib(url)
    except Exception as exc:
        if isinstance(exc, ssl.SSLCertVerificationError):
            raise
        if not _is_unexpected_tls_eof(exc):
            raise
        return _get_json_with_curl(url)


class V2EXChannel(Channel):
    name = "v2ex"
    description = "V2EX 节点、主题与回复"
    backends = ["V2EX API (public)"]
    tier = 0

    def can_handle(self, url: str) -> bool:
        from open_web_intel.utils.url import host_matches

        return host_matches(url, "v2ex.com")

    def check(self, config=None):
        try:
            _get_json(
                "https://www.v2ex.com/api/topics/show.json?node_name=python&page=1"
            )
            self.active_backend = self.backends[0]
            return "ok", "公开 API 可用（热门主题、节点浏览、主题详情、用户信息）"
        except Exception as exc:
            self.active_backend = None
            return (
                "warn",
                f"V2EX API 连接失败（可能需要代理）：{scrub_url_credentials(exc)}",
            )

    def _topic_dict(self, item: dict, fallback_node: str = "") -> dict:
        node = item.get("node") or {}
        content = item.get("content", "") or ""
        return {
            "id": item.get("id", 0),
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "replies": item.get("replies", 0),
            "node_name": node.get("name", fallback_node),
            "node_title": node.get("title", ""),
            "content": content[:200],
            "created": item.get("created", 0),
        }

    def get_hot_topics(self, limit: int = 20) -> list:
        """Return hot topics as a list of dicts (title, url, replies, node...)."""
        data = _get_json("https://www.v2ex.com/api/topics/hot.json")
        return [self._topic_dict(item) for item in data[:limit]]

    def get_node_topics(self, node_name: str, limit: int = 20) -> list:
        """Return the latest topics for *node_name* (e.g. "python")."""
        data = _get_json(
            _v2ex_url("/api/topics/show.json", node_name=node_name, page=1)
        )
        return [self._topic_dict(item, node_name) for item in data[:limit]]

    def get_topic(self, topic_id: int) -> dict:
        """Return one topic's detail plus its first page of replies."""
        topic_data = _get_json(_v2ex_url("/api/topics/show.json", id=topic_id))
        topic = topic_data[0] if isinstance(topic_data, list) and topic_data else (
            topic_data if isinstance(topic_data, dict) else {}
        )

        node = topic.get("node") or {}
        member = topic.get("member") or {}

        try:
            replies_raw = _get_json(
                _v2ex_url("/api/replies/show.json", topic_id=topic_id, page=1)
            )
        except Exception:
            replies_raw = []

        replies = [
            {
                "author": (reply.get("member") or {}).get("username", ""),
                "content": reply.get("content", ""),
                "created": reply.get("created", 0),
            }
            for reply in (replies_raw or [])
        ]

        return {
            "id": topic.get("id", topic_id),
            "title": topic.get("title", ""),
            "url": topic.get("url", f"{_API_BASE}/t/{quote(str(topic_id), safe='')}"),
            "content": topic.get("content", ""),
            "replies_count": topic.get("replies", 0),
            "node_name": node.get("name", ""),
            "node_title": node.get("title", ""),
            "author": member.get("username", ""),
            "created": topic.get("created", 0),
            "replies": replies,
        }

    def get_user(self, username: str) -> dict:
        """Return a member profile as a dict."""
        data = _get_json(_v2ex_url("/api/members/show.json", username=username))
        return {
            "id": data.get("id", 0),
            "username": data.get("username", username),
            "url": data.get(
                "url", f"{_API_BASE}/member/{quote(str(username), safe='')}"
            ),
            "website": data.get("website", ""),
            "twitter": data.get("twitter", ""),
            "psn": data.get("psn", ""),
            "github": data.get("github", ""),
            "btc": data.get("btc", ""),
            "location": data.get("location", ""),
            "bio": data.get("bio", ""),
            "avatar": data.get("avatar_large", data.get("avatar_normal", "")),
            "created": data.get("created", 0),
        }

    def search(self, query: str, limit: int = 10) -> list:
        """V2EX has no public search endpoint; return a single notice dict."""
        search_url = _v2ex_url("/", q=query)
        return [
            {
                "error": (
                    "V2EX 公开 API 不提供搜索端点。"
                    f"建议直接访问：{search_url}"
                )
            }
        ]
