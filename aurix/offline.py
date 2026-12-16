"""Offline mode: fail-closed network guard (opt-in, default off).

``AURIX_OFFLINE=1`` (also true/yes/on) blocks every non-loopback
network target at the existing chokepoints (provider HTTP,
authorized web fetch, SearXNG adapter, peer consultation,
provider factory) *before* any DNS/socket work. Loopback stays
allowed: a local model server (Ollama/llama.cpp on localhost) is
the offline model, not an external call. In-process providers
(ngram, structured) never touch the network either way.

Default (env unset) is exactly the previous behaviour. Gate:
research/offline_peer_web_e2e.py (socket/DNS monkeypatched to
count attempts; offline suite must attempt zero external calls).
"""

from __future__ import annotations

import ipaddress
import os
from urllib.parse import urlparse

_TRUTHY = {"1", "true", "yes", "on"}


def offline_enabled() -> bool:
    return os.getenv("AURIX_OFFLINE", "").strip().lower() in _TRUTHY


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    normalized = host.rstrip(".").lower()
    if normalized in {"localhost", "localhost.localdomain"} or \
            normalized.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def is_loopback_url(url: str) -> bool:
    try:
        return is_loopback_host(urlparse(url).hostname)
    except ValueError:
        return False


def assert_network_allowed(url: str, *, action: str = "network access") -> None:
    """Raise PermissionError offline for any non-loopback target."""
    if offline_enabled() and (
            not isinstance(url, str)
            or any(ord(c) <= 0x20 or ord(c) == 0x7F or c == "\\"
                   for c in url)
            or not is_loopback_url(url)):
        raise PermissionError(
            f"AURIX_OFFLINE is set: {action} to a non-loopback "
            "endpoint is blocked (fail-closed, before DNS/socket)"
        )
