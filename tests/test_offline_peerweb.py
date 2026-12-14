"""Offline fail-closed, peer envelope/local node, navigation opt-in.

Gate: research/offline_peer_web_e2e.py (socket/DNS counted).
"""

import json

import pytest

from aurix.offline import assert_network_allowed, offline_enabled
from aurix.peerweb import (EmbeddedSurface, LocalPeerNode,
                           NavigationSession, PeerEnvelope)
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


def test_navigation_single_surface_tab_optional(monkeypatch):
    monkeypatch.delenv("AURIX_OFFLINE", raising=False)
    nav = NavigationSession(
        allowed_domains=["docs.example.org", "spec.example.net"],
        user_granted=True, fetch=_fixture_fetch)
    nav.navigate("https://docs.example.org/a")
    nav.follow_link(0)  # default: same surface, no tab created
    assert len(nav.spaces) == 2 and nav.tabs == []
    assert nav.current.url.endswith("/b") and nav.active is nav.current
    nav.switch_space(0)
    nav.follow_link(0, as_tab=True)  # tab only if the user wants one
    assert len(nav.spaces) == 3 and len(nav.tabs) == 1
    nav.switch_space(0)
    assert nav.current.url.endswith("/a")
    nav.switch_tab(0)
    assert nav.current.url.endswith("/b")
    nav.close_tab(0)  # unpins the view, keeps the space
    assert nav.tabs == [] and len(nav.spaces) == 3
    with pytest.raises(ValueError):
        nav.navigate("https://docs.example.org/a", as_tab=1)


def test_envelope_type_strict_and_reply_bounded():
    base = {"version": 1, "message_id": "m1", "sender": "a",
            "kind": "ping", "body": ""}
    for bad in ({**base, "version": True}, {**base, "version": "1"},
                {**base, "message_id": 123}, {**base, "sender": None},
                {**base, "kind": 7}):
        with pytest.raises(ValueError):
            PeerEnvelope.from_dict(bad)
    node = LocalPeerNode("b", StructuredProvider())
    reply = node.handle(PeerEnvelope(
        message_id="x" * 64, sender="a", kind="ping", body=""))
    assert len(reply.message_id) <= 64


def test_peer_sender_allowlist_and_replay():
    node = LocalPeerNode("b", StructuredProvider(),
                         allowed_senders=["a"])
    env = PeerEnvelope(message_id="m1", sender="a",
                       kind="ping", body="")
    node.handle(env)
    with pytest.raises(ValueError):
        node.handle(env)  # replay
    with pytest.raises(PermissionError):
        node.handle(PeerEnvelope(message_id="m2", sender="mallory",
                                 kind="ping", body=""))


def test_navigation_credential_params_and_caps(monkeypatch):
    monkeypatch.delenv("AURIX_OFFLINE", raising=False)

    def fetch(url, *, allowed_domains):
        return {"content": "x" * 300000,
                "links": ["https://docs.example.org/"] * 300}

    nav = NavigationSession(allowed_domains=["docs.example.org"],
                            user_granted=True, fetch=fetch, max_tabs=2)
    for url in ("https://docs.example.org/a?api_key=s",
                "https://docs.example.org/a#token=s"):
        with pytest.raises(ValueError):
            nav.open_tab(url)
    assert nav.tabs == []
    tab = nav.open_tab("https://docs.example.org/a")
    assert len(tab.content) == 200000 and len(tab.links) == 200
    nav.open_tab("https://docs.example.org/a")
    with pytest.raises(ValueError):
        nav.open_tab("https://docs.example.org/a")
    with pytest.raises(ValueError):
        nav.switch_tab(True)


def test_offline_parser_divergence_refused(monkeypatch):
    monkeypatch.setenv("AURIX_OFFLINE", "1")
    assert_network_allowed("http://localhost:11434/api/chat")
    for url in ("http://local host:11434/",
                "http://localhost\\@evil.com/"):
        with pytest.raises(PermissionError):
            assert_network_allowed(url)


def test_embedded_surface_offline_local_content(monkeypatch):
    monkeypatch.setenv("AURIX_OFFLINE", "1")
    surface = EmbeddedSurface(content={
        "inicio": {"title": "Inicio", "body": "oi", "links": ["docs"]},
        "docs": {"title": "Docs", "body": "doc", "links": []}})
    assert surface.describe()["component"] == "aurix-surface"
    surface.open("inicio")
    surface.follow_link(0)
    state = surface.state()
    assert [s["id"] for s in state["spaces"]] == ["inicio", "docs"]
    assert state["tabs"] == [] and state["current"] == "docs"
    surface.pin_tab("inicio")
    assert surface.state()["tabs"] == ["inicio"]
    for bad in ("https://example.com/x", "nao-existe"):
        with pytest.raises((PermissionError, ValueError)):
            surface.open(bad)
    assert len(surface.state()["spaces"]) == 2


def test_surface_snapshot_restore_offline(monkeypatch):
    import copy
    import json
    monkeypatch.setenv("AURIX_OFFLINE", "1")
    content = {"a": {"title": "A", "body": "corpo a", "links": ["b"]},
               "b": {"title": "B", "body": "corpo b", "links": []}}
    surf = EmbeddedSurface(content=copy.deepcopy(content), host="h1")
    surf.open("a")
    surf.follow_link(0)
    surf.pin_tab("b")
    surf.back()
    snap = json.loads(json.dumps(surf.snapshot()))
    assert "corpo a" not in json.dumps(snap)
    restored = EmbeddedSurface(content=copy.deepcopy(content), host="h1")
    restored.restore(snap)
    assert restored.state() == surf.state()
    assert restored.forward().url == "b"
    for mutate in (lambda b: b.__setitem__("host", "outro"),
                   lambda b: b["spaces"].append(
                       {"id": "https://evil.example", "tab": False}),
                   lambda b: b.__setitem__("extra", 1)):
        bad = copy.deepcopy(snap)
        mutate(bad)
        before = restored.state()
        with pytest.raises((ValueError, PermissionError)):
            restored.restore(bad)
        assert restored.state() == before
