# -*- coding: utf-8 -*-
"""Web — read any public URL with a direct local fetch.

The page is downloaded straight from the source (no third-party reader proxy)
and converted to readable Markdown locally, so content never leaves the
machine. Outbound targets are validated against SSRF (private IPs, loopback,
cloud metadata endpoints and lookalike hosts are rejected) before any network
I/O happens.
"""

import urllib.request
from html.parser import HTMLParser
from typing import Optional

from open_web_intel.utils.url import normalize_public_http_url

from .base import Channel

_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024
_ANTIBOT_SCAN_BYTES = 4096
_META_SCAN_BYTES = 2048


def _is_antibot_page(body: bytes) -> bool:
    """Recognise high-confidence Cloudflare / captcha challenge responses."""
    sample = body[:_ANTIBOT_SCAN_BYTES].decode("utf-8", errors="ignore").casefold()

    captcha_warning = "warning:" in sample and "requiring captcha" in sample
    challenge_structure = any(
        marker in sample
        for marker in (
            "title: just a moment...",
            "## performing security verification",
            "title: attention required! | cloudflare",
        )
    )
    cloudflare_block = "title: attention required! | cloudflare" in sample and (
        "ray id" in sample or "/cdn-cgi/challenge-platform/" in sample
    )
    return (captcha_warning and challenge_structure) or cloudflare_block


def _decode_body(body: bytes, content_type: Optional[str]) -> str:
    """Decode a response body honouring a declared charset, defaulting to UTF-8."""
    charset = None
    if content_type:
        for part in content_type.split(";")[1:]:
            part = part.strip()
            if part.lower().startswith("charset="):
                charset = part.split("=", 1)[1].strip("\"' ")
                break
    if not charset:
        head = body[:_META_SCAN_BYTES].decode("ascii", errors="ignore").lower()
        marker = 'charset='
        if marker in head:
            rest = head.split(marker, 1)[1]
            charset = rest.split(">", 1)[0].split('"', 1)[0].split("'", 1)[0]
            charset = charset.strip().split()[0] if charset.strip() else None
    try:
        return body.decode(charset or "utf-8", errors="replace")
    except (LookupError, UnicodeDecodeError):
        return body.decode("utf-8", errors="replace")


class _HtmlToMarkdown(HTMLParser):
    """Small HTML parser that emits readable Markdown text."""

    _BLOCK = {"p", "div", "section", "article", "header", "footer", "main",
              "aside", "nav", "ul", "ol", "table", "tr", "blockquote", "pre",
              "form", "figure", "details"}
    _HEADING = {"h1", "h2", "h3", "h4", "h5", "h6"}
    _SKIP = {"script", "style", "noscript", "template", "svg", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip_depth = 0
        self._link_href = None

    def _emit(self, text: str):
        if text:
            self.parts.append(text)

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self._SKIP:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in self._HEADING:
            self._emit(f"\n\n{'#' * int(tag[1])} ")
        elif tag == "li":
            self._emit("\n- ")
        elif tag == "br":
            self._emit("\n")
        elif tag in self._BLOCK:
            self._emit("\n\n")
        elif tag == "a":
            href = dict(attrs).get("href", "")
            self._link_href = href if href.startswith(("http://", "https://")) else None
            if self._link_href:
                self._emit("[")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self._SKIP:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in self._HEADING or tag in self._BLOCK or tag == "li":
            self._emit("\n\n")
        elif tag == "a":
            if self._link_href:
                self._emit(f"]({self._link_href})")
                self._link_href = None

    def handle_data(self, data):
        if self._skip_depth:
            return
        self._emit(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        # Collapse runs of blank lines.
        lines = [line.rstrip() for line in raw.splitlines()]
        out = []
        blank = False
        for line in lines:
            if not line:
                if not blank:
                    out.append("")
                blank = True
            else:
                out.append(line)
                blank = False
        return "\n".join(out).strip()


def html_to_text(html: str) -> str:
    """Convert an HTML document to readable Markdown text."""
    parser = _HtmlToMarkdown()
    parser.feed(html)
    parser.close()
    return parser.text()


class WebChannel(Channel):
    name = "web"
    description = "任意网页（本地抓取）"
    backends = ["本地抓取 (urllib)"]
    tier = 0

    def can_handle(self, url: str) -> bool:
        return True  # Fallback — handles any public URL.

    def check(self, config=None):
        # Always-available local fallback: no external command, no network probe.
        self.active_backend = self.backends[0]
        return "ok", "本地直接抓取任意公开网页（不经第三方服务，数据不出本机）"

    def read(self, url: str) -> str:
        """Fetch *url* directly and return its Markdown text."""
        url = normalize_public_http_url(url)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": _UA, "Accept": "text/html,application/xhtml+xml"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read(_MAX_RESPONSE_BYTES + 1)
            content_type = resp.headers.get("Content-Type")
        if len(body) > _MAX_RESPONSE_BYTES:
            raise ValueError(
                f"response exceeds {_MAX_RESPONSE_BYTES} byte limit"
            )
        if _is_antibot_page(body):
            raise RuntimeError(
                "目标站点返回了反爬验证页，未获取到内容；"
                "请改用站点专用工具或浏览器读取"
            )
        return html_to_text(_decode_body(body, content_type))
