"""Offline fail-closed, peer envelope/local node, navigation opt-in.

Gate: research/offline_peer_web_e2e.py (socket/DNS counted).
"""

import json

import pytest

from aurix.offline import assert_network_allowed, offline_enabled
from aurix.peerweb import LocalPeerNode, NavigationSession, PeerEnvelope
from aurix.providers.structured import StructuredProvider


def test_offline_default_off_and_loopback_allowed(monkeypatch):
    monkeypatch.delenv("AURIX_OFFLINE", raising=False)
    assert offline_enabled() is False
    assert_network_allowed("https://api.example.com/v1")  # default intact
    monkeypatch.setenv("AURIX_OFFLINE", "1")
    assert offline_enabled() is True
    assert_network_allowed("http://localhost:11434/api/chat")
    assert_network_allowed("http://127.0.0.1:1234/v1")
    with pytest.raises(PermissionError):
        assert_network_allowed("https://api.example.com/v1")


def test_offline_consult_blocks_remote_peer(monkeypatch):
    from aurix.collaboration import consult_other_ais

    monkeypatch.setenv("AURIX_OFFLINE", "1")
    monkeypatch.setenv("AURIX_PEER_PROVIDERS", json.dumps([{
        "name": "remote1", "provider": "openai-compatible",
        "model": "m", "base_url": "https://api.example.com/v1"}]))
    result = consult_other_ais("hello")
    assert result["status"] == "offline_blocked"
    assert result["offline_blocked"] == ["remote1"]
    assert result["consultations"] == []


def test_peer_envelope_strict_and_local_exchange():
    env = PeerEnvelope(message_id="m1", sender="aurix-a",
                       kind="consult", body="pergunta")
    assert PeerEnvelope.from_dict(env.to_dict()) == env
    for bad in ({**env.to_dict(), "extra": 1},
                {**env.to_dict(), "api_key": "x"},
                {**env.to_dict(), "body": "x" * 12001},
                {**env.to_dict(), "kind": "exec"}):
        with pytest.raises(ValueError):
            PeerEnvelope.from_dict(bad)
    node = LocalPeerNode("aurix-b", StructuredProvider())
    assert node.handle(env).kind == "response"
    ping = PeerEnvelope(message_id="m2", sender="aurix-a",
                        kind="ping", body="")
    assert node.handle(ping).body == "pong"


def _fixture_fetch(url, *, allowed_domains):
    pages = {
        "https://docs.example.org/a": {
            "content": "A", "links": ["https://spec.example.net/b"]},
        "https://spec.example.net/b": {"content": "B", "links": []},
    }
    if url not in pages:
        raise PermissionError("robots.txt disallows this fetch")
    return {"url": url, **pages[url]}


def test_navigation_requires_grant_and_respects_blocks(monkeypatch):
    monkeypatch.delenv("AURIX_OFFLINE", raising=False)
    allowed = ["docs.example.org", "spec.example.net"]
    nav = NavigationSession(allowed_domains=allowed, fetch=_fixture_fetch)
    with pytest.raises(PermissionError):
        nav.open_tab("https://docs.example.org/a")
    nav = NavigationSession(allowed_domains=allowed, user_granted=True,
                            blocked_domains=["spec.example.net"],
                            fetch=_fixture_fetch)
    with pytest.raises(PermissionError):
        nav.open_tab("https://spec.example.net/b")
    with pytest.raises(PermissionError):
        nav.open_tab("https://docs.example.org/robots-blocked")
    with pytest.raises(ValueError):
        nav.open_tab("https://user:pass@docs.example.org/a")
    assert nav.tabs == []
    monkeypatch.setenv("AURIX_OFFLINE", "1")
    with pytest.raises(PermissionError):
        nav.open_tab("https://docs.example.org/a")


def test_navigation_tab_flow(monkeypatch):
    monkeypatch.delenv("AURIX_OFFLINE", raising=False)
    nav = NavigationSession(
        allowed_domains=["docs.example.org", "spec.example.net"],
        user_granted=True, fetch=_fixture_fetch)
    nav.open_tab("https://docs.example.org/a")
    nav.follow_link(0)
    assert len(nav.tabs) == 2 and nav.active.url.endswith("/b")
    nav.switch_tab(0)
    assert nav.active.url.endswith("/a")
    nav.close_tab(1)
    assert len(nav.tabs) == 1
