# -*- coding: utf-8 -*-
"""Dedicated tests for the ``web`` channel.

``web`` is the tier-0 catch-all: ``can_handle`` must accept *anything* so it
can back-stop every other channel, ``check`` must report ready without touching
the network, and ``read`` must fetch the page directly (no third-party reader)
and convert it to Markdown locally.
"""

from unittest.mock import MagicMock, patch

import pytest

from open_web_intel.channels.web import (
    _MAX_RESPONSE_BYTES,
    _UA,
    WebChannel,
    html_to_text,
)


def _resp(body=b"# Example\nfull text\n", content_type="text/html; charset=utf-8"):
    """A urlopen() return value usable as a context manager."""
    cm = MagicMock()
    ctx = cm.__enter__.return_value
    ctx.read.return_value = body
    ctx.headers.get.return_value = content_type
    return cm


# --- can_handle: universal fallback contract ---

def test_can_handle_accepts_any_url():
    channel = WebChannel()
    for sample in [
        "https://example.com",
        "http://example.com/path?q=1",
        "example.com",
        "ftp://files.example.com/readme.txt",
        "not a url at all",
        "",
    ]:
        assert channel.can_handle(sample) is True, sample


# --- check: ready without any network probe (零开销兜底) ---

def test_check_is_ok_and_touches_no_network():
    channel = WebChannel()
    with patch("urllib.request.urlopen") as mock_open:
        status, message = channel.check()
    assert status == "ok"
    assert channel.active_backend == "本地抓取 (urllib)"
    assert "本地" in message
    assert "Jina" not in message
    mock_open.assert_not_called()


# --- read: direct local fetch + Markdown conversion ---

def test_read_fetches_source_directly_not_via_reader_proxy():
    channel = WebChannel()
    with patch("urllib.request.urlopen", return_value=_resp()) as mock_open:
        out = channel.read("https://example.com/article")
    req = mock_open.call_args.args[0]
    # Direct source fetch — no reader proxy host anywhere in the URL.
    assert req.full_url == "https://example.com/article"
    assert "r.jina.ai" not in req.full_url
    assert "# Example" in out
    assert "full text" in out


def test_read_prepends_https_for_schemeless_url():
    channel = WebChannel()
    with patch("urllib.request.urlopen", return_value=_resp()) as mock_open:
        channel.read("example.com/article")
    req = mock_open.call_args.args[0]
    assert req.full_url == "https://example.com/article"


def test_read_preserves_existing_http_scheme():
    channel = WebChannel()
    with patch("urllib.request.urlopen", return_value=_resp()) as mock_open:
        channel.read("http://example.com")
    req = mock_open.call_args.args[0]
    assert req.full_url == "http://example.com"


def test_read_sends_browser_headers_and_timeout():
    channel = WebChannel()
    with patch("urllib.request.urlopen", return_value=_resp()) as mock_open:
        channel.read("https://example.com")
    req = mock_open.call_args.args[0]
    assert req.headers["User-agent"] == _UA
    assert "text/html" in req.headers["Accept"]
    assert mock_open.call_args.kwargs["timeout"] == 30


def test_read_converts_html_to_markdown():
    html = (
        b"<html><head><title>Example</title></head><body>"
        b"<h1>Title</h1><p>Hello <b>world</b>.</p>"
        b"</body></html>"
    )
    channel = WebChannel()
    with patch("urllib.request.urlopen", return_value=_resp(html)):
        out = channel.read("https://example.com")
    assert "Title" in out
    assert "Hello world." in out


def test_html_to_text_strips_scripts_and_styles():
    html = "<script>alert('x')</script><style>.a{}</style><p>visible</p>"
    out = html_to_text(html)
    assert "visible" in out
    assert "alert" not in out


def test_html_to_text_renders_links_and_lists():
    html = '<a href="https://example.com">link</a><ul><li>one</li><li>two</li></ul>'
    out = html_to_text(html)
    assert "[link](https://example.com)" in out
    assert "- one" in out
    assert "- two" in out


def test_read_decodes_declared_charset():
    channel = WebChannel()
    body = "<p>café</p>".encode("latin-1")
    with patch(
        "urllib.request.urlopen",
        return_value=_resp(body, content_type="text/html; charset=latin-1"),
    ):
        out = channel.read("https://example.com")
    assert "café" in out


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/file",
        "http://localhost/admin",
        "http://intranet/admin",
        "http://home.arpa/admin",
        "http://metadata.google.internal/latest/meta-data",
        "http://127.0.0.1/private",
        "http://127.1/private",
        "http://169.254.169.254/latest/meta-data",
        "http://192.168.1/private",
        "http://0/private",
        "http://2130706433/private",
        "http://0x7f000001/private",
        "http://0177.0.0.1/private",
        "http://2852039166/latest/meta-data",
        "http://0xA9FEA9FE/latest/meta-data",
        "http://[::1]/private",
        "http://[::ffff:127.0.0.1]/private",
        "http://localhost./admin",
        "http://127.0.0.1\\example.com/private",
        "https://user:password@example.com/private",
    ],
)
def test_read_rejects_non_public_urls_before_network(url):
    channel = WebChannel()

    with patch("urllib.request.urlopen") as mock_open:
        with pytest.raises(ValueError, match="public HTTP"):
            channel.read(url)

    mock_open.assert_not_called()


@pytest.mark.parametrize(
    "url", ["https://8.8.8.8/page", "http://010.010.010.010/page"]
)
def test_read_allows_public_literal_addresses(url):
    channel = WebChannel()
    with patch("urllib.request.urlopen", return_value=_resp()) as mock_open:
        channel.read(url)
    mock_open.assert_called_once()


def test_read_accepts_response_at_exact_size_limit():
    channel = WebChannel()
    response = _resp(b"x" * _MAX_RESPONSE_BYTES)

    with patch("urllib.request.urlopen", return_value=response):
        out = channel.read("https://example.com/exact")

    assert len(out) == _MAX_RESPONSE_BYTES
    response.__enter__.return_value.read.assert_called_once_with(
        _MAX_RESPONSE_BYTES + 1
    )


def test_read_rejects_oversized_response():
    channel = WebChannel()
    response = _resp(b"x" * (_MAX_RESPONSE_BYTES + 1))

    with patch("urllib.request.urlopen", return_value=response):
        with pytest.raises(ValueError, match="response exceeds"):
            channel.read("https://example.com/large")

    response.__enter__.return_value.read.assert_called_once_with(
        _MAX_RESPONSE_BYTES + 1
    )


@pytest.mark.parametrize(
    "body",
    [
        (
            "Title: Just a moment...\n\n"
            "URL Source: https://imginn.com/instagram/\n\n"
            "Warning: This page maybe requiring CAPTCHA\n\n"
            "Markdown Content:\n\n"
            "## Performing security verification\n"
        ),
        (
            "Title: Attention Required! | Cloudflare\n\n"
            "Sorry, you have been blocked.\n\nRay ID: 1234567890abcdef\n"
        ),
    ],
)
def test_read_rejects_high_confidence_antibot_pages(body):
    channel = WebChannel()

    with patch(
        "urllib.request.urlopen", return_value=_resp(body.encode("utf-8"))
    ) as mock_open:
        with pytest.raises(RuntimeError, match="反爬验证页"):
            channel.read("https://example.com/protected")

    mock_open.assert_called_once()


@pytest.mark.parametrize(
    "body",
    [
        "# A guide to security verification\n",
        "# DDoS protection explained\n",
        "# Checking your browser automation\n",
        "# Please turn JavaScript on for progressive enhancement\n",
        "# A history of cf-browser-verify\n",
        "Title: Just a moment...\n\nA short-story review.\n",
    ],
)
def test_read_does_not_reject_single_generic_antibot_terms(body):
    channel = WebChannel()

    with patch("urllib.request.urlopen", return_value=_resp(body.encode("utf-8"))):
        out = channel.read("https://example.com/article")
    assert isinstance(out, str)
