"""Shared, bounded HTTP policy for model providers.

Both HTTP providers must behave identically at the trust boundary: remote
endpoints require HTTPS (plain HTTP only for loopback), proxy/CA environment
variables never redirect prompts or credentials (``trust_env=False``),
redirects are not followed, and response bodies are streamed under a hard
byte cap before any JSON parsing. Error messages carry only the HTTP status,
never the response body, which could echo credentials or prompt content.
"""

from __future__ import annotations

import ipaddress
import json
from typing import Any
from urllib.parse import urlparse

import httpx

from aurix.offline import assert_network_allowed

MAX_PROVIDER_RESPONSE_BYTES = 4 * 1024 * 1024


def validate_provider_base_url(base_url: str, *, label: str) -> str:
    """Validate a provider base URL and return it without a trailing slash."""
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError(f"{label} base URL must be an absolute HTTP(S) URL without credentials")
    candidate = base_url.strip().rstrip("/")
    if any(ord(char) <= 0x20 or ord(char) == 0x7F for char in candidate):
        raise ValueError(f"{label} base URL must be an absolute HTTP(S) URL without credentials")
    parsed = urlparse(candidate)
    try:
        # Accessing .port raises ValueError for out-of-range/invalid ports.
        _ = parsed.port
    except ValueError as exc:
        raise ValueError(f"{label} base URL has an invalid port") from exc
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or "?" in candidate
        or "#" in candidate
    ):
        raise ValueError(f"{label} base URL must be an absolute HTTP(S) URL without credentials")
    host = parsed.hostname.rstrip(".").lower()
    is_loopback = host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost")
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if parsed.scheme == "http" and not is_loopback:
        raise ValueError(
            f"Remote {label} endpoints must use HTTPS; HTTP is allowed only for loopback"
        )
    return candidate


def post_json_bounded(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any],
    timeout: float,
    max_bytes: int = MAX_PROVIDER_RESPONSE_BYTES,
) -> Any:
    """POST JSON and parse the response under a hard byte cap, without env proxies."""
    assert_network_allowed(url, action="provider request")
    timeout = max(1.0, float(timeout))
    with httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(5.0, timeout)),
        trust_env=False,
        follow_redirects=False,
    ) as client, client.stream(
        "POST", url, headers=headers, json=json_body
    ) as response:
        if response.status_code >= 300:
            # Never include the body: it may echo credentials or prompts.
            raise RuntimeError(f"Provider request failed with HTTP {response.status_code}")
        body = bytearray()
        for chunk in response.iter_bytes():
            if len(body) + len(chunk) > max_bytes:
                raise RuntimeError("Provider response exceeded the size limit")
            body.extend(chunk)
    try:
        return json.loads(bytes(body))
    except (ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError("Unexpected response from model server") from exc
