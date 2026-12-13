"""Shared Claude client + vision helper, reused by the profiling/ and matching/ packages."""

import base64
import ipaddress
import json
import mimetypes
import socket
import urllib.request
from urllib.parse import urlparse

from anthropic import Anthropic
from langsmith.wrappers import wrap_anthropic

from kol_matcher.config import CLAUDE_MODEL

MODEL = CLAUDE_MODEL

_ALLOWED_IMAGE_MEDIA_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}


def make_client() -> Anthropic:
    """Anthropic client wrapped for automatic LangSmith tracing."""
    return wrap_anthropic(Anthropic())


def parse_json_response(response) -> dict:
    """Parse a structured-output (json_schema) response: the JSON is in its first text block."""
    text = next(block.text for block in response.content if block.type == "text")
    return json.loads(text)


def _is_safe_public_url(url: str) -> bool:
    """Reject anything that isn't a plain http(s) URL resolving to a public IP address —
    an SSRF guard, since these URLs come from scraped Facebook/TikTok content an
    attacker could influence. Resolves the hostname via socket.getaddrinfo (not a string
    pattern match), so numeric-IP-encoding bypasses (hex/octal/decimal) are covered too.
    Does not defend against DNS rebinding (would need a pinned-connection HTTP client)."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        resolved_ips = {info[4][0] for info in socket.getaddrinfo(parsed.hostname, None)}
    except socket.gaierror:
        return False
    return all(ipaddress.ip_address(ip).is_global for ip in resolved_ips)


def fetch_image_as_base64(url: str, timeout: float = 15.0) -> dict | None:
    """Download an image ourselves and return a base64 image content block. Claude's
    URL-based image source is blocked by some hosts' robots.txt (e.g. fbcdn.net), so
    downloading and sending base64 bytes avoids that. Returns None on any failure so a
    single bad/dead/unsafe link doesn't break the whole request."""
    if not _is_safe_public_url(url):
        return None

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
            media_type = resp.headers.get_content_type() or mimetypes.guess_type(url)[0] or "image/jpeg"
    except Exception:
        return None

    if media_type not in _ALLOWED_IMAGE_MEDIA_TYPES:
        return None

    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": base64.standard_b64encode(data).decode("utf-8"),
        },
    }
