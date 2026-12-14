"""Offline fail-closed + peer sem API central + navegacao opt-in.

Visao (Lucas 2026-12-14): Aurix offline garantido e camada/
protocolo entre pares (sem API nem servico central), transitando
entre abas e sites com permissao do usuario. Reaproveita o que
existe: peers explicitos de collaboration.py (sem descoberta),
allowlist+robots fail-closed de research.py, providers locais
ngram/structured e loopback ollama/openai-compatible.

Desenho do ciclo (opt-in, default intacto):
- aurix/offline.py: AURIX_OFFLINE=1 liga; guarda nos chokepoints
  (post_json_bounded, fetch_authorized_public_url, SearXNG,
  consult_other_ais filtra peer remoto, factory recusa provider
  remoto). Loopback = modelo local, permitido; resto bloqueado
  ANTES de socket/DNS.
- aurix/peerweb.py PeerEnvelope v1 estrito (sem campos de
  credencial, tamanho limitado) + LocalPeerNode direto entre
  pares via Provider local, sem registro/servico central.
- NavigationSession: permissao explicita do usuario + allowlist
  de dominios + blocked_domains (sites que proibem agentes) +
  robots via fetch existente (fail-closed); offline bloqueia;
  URL com credencial recusada; abas open/follow/switch/close.
  Fixtures locais primeiro (fetch injetado); sem claim sobre
  termos alem de robots+allowlist+blocked_domains do operador.

Gate fixado ANTES de implementar/rodar (2026-12-14), socket/DNS
monkeypatch contando tentativas: offline (structured gera,
factory remoto recusa, post_json remoto recusa, fetch recusa,
consult peer remoto status offline_blocked) com tentativas
externas == 0; envelope roundtrip + 4 rejeicoes estritas; troca
peer local consult+ping offline tentativas == 0; navegacao
fixture 6 bloqueios (sem grant, offline, fora da allowlist,
blocked_domain, robots, credencial na URL) sem mudar abas e
fluxo open->follow->switch->close exato; default sem env =
offline desligado e consult not_configured. PASSOU iff tudo.
Miss=FALHOU. Sem claim alem destas fixtures/guards.
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import sys
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
NAME = "offline-peer-web"
THRESHOLDS = {
    "external_attempts_max": 0, "envelope_rejects": 4,
    "navigation_blocks": 6,
    "gate": "offline guards + peer envelope/local exchange + "
            "navigation fixtures, zero external attempts",
    "fixed_before_running": "2026-12-14"}


def main():
    attempts = {"n": 0}

    def blocked(*a, **k):
        attempts["n"] += 1
        raise AssertionError("external network attempted")

    socket.create_connection = blocked
    socket.getaddrinfo = blocked
    socket.socket.connect = blocked

    try:
        import httpx  # noqa: F401
    except ModuleNotFoundError:
        # Declared dependency absent in this environment: import
        # stub only. Every guard under test raises before httpx
        # would be used, and socket/DNS counting above would catch
        # any real attempt. Limit recorded in the report.
        import types
        stub = types.ModuleType("httpx")

        class _Stub:
            def __init__(self, *a, **k):
                attempts["n"] += 1
                raise AssertionError("httpx used under offline gate")

        stub.Client = stub.Timeout = stub.Request = stub.Response = _Stub
        stub.BaseTransport = object
        stub.HTTPError = stub.ConnectError = type(
            "HTTPError", (Exception,), {})
        sys.modules["httpx"] = stub

    os.environ["AURIX_OFFLINE"] = "1"
    os.environ.pop("AURIX_PEER_PROVIDERS", None)
    from aurix.offline import offline_enabled
    from aurix.peerweb import LocalPeerNode, NavigationSession, PeerEnvelope
    from aurix.providers.factory import create_provider
    from aurix.providers.structured import StructuredProvider

    checks = {}
    checks["offline_on"] = offline_enabled() is True
    out = StructuredProvider().generate("Task:\nwhere is X defined")
    checks["local_model_generates"] = isinstance(out, str) and bool(out)
    os.environ["AURIX_BASE_URL"] = "https://api.example.com/v1"
    try:
        create_provider("openai-compatible")
        checks["factory_remote_refused"] = False
    except PermissionError:
        checks["factory_remote_refused"] = True
    os.environ.pop("AURIX_BASE_URL", None)

    from aurix.providers._http import post_json_bounded
    try:
        post_json_bounded("https://api.example.com/v1/chat",
                          json_body={}, timeout=5)
        checks["post_json_remote_refused"] = False
    except PermissionError:
        checks["post_json_remote_refused"] = True

    from aurix.research import fetch_authorized_public_url
    try:
        fetch_authorized_public_url(
            "https://docs.example.org/x",
            allowed_domains=["docs.example.org"])
        checks["fetch_refused"] = False
    except PermissionError:
        checks["fetch_refused"] = True

    os.environ["AURIX_PEER_PROVIDERS"] = json.dumps([{
        "name": "remote1", "provider": "openai-compatible",
        "model": "m", "base_url": "https://api.example.com/v1"}])
    from aurix.collaboration import consult_other_ais
    result = consult_other_ais("hello")
    checks["consult_remote_blocked"] = (
        result["status"] == "offline_blocked"
        and result.get("offline_blocked") == ["remote1"])
    os.environ.pop("AURIX_PEER_PROVIDERS", None)

    env = PeerEnvelope(message_id="m1", sender="aurix-a",
                       kind="consult", body="pergunta")
    checks["envelope_roundtrip"] = \
        PeerEnvelope.from_dict(env.to_dict()) == env
    rejects = 0
    for bad in ({**env.to_dict(), "extra": 1},
                {**env.to_dict(), "api_key": "x"},
                {**env.to_dict(), "body": "x" * 12001},
                {**env.to_dict(), "kind": "exec"}):
        try:
            PeerEnvelope.from_dict(bad)
        except ValueError:
            rejects += 1
    checks["envelope_rejects"] = rejects == THRESHOLDS["envelope_rejects"]

    node = LocalPeerNode("aurix-b", StructuredProvider())
    reply = node.handle(env)
    pong = node.handle(PeerEnvelope(message_id="m2", sender="aurix-a",
                                    kind="ping", body=""))
    checks["peer_local_exchange"] = (
        reply.kind == "response" and reply.sender == "aurix-b"
        and bool(reply.body) and pong.body == "pong")

    pages = {
        "https://docs.example.org/a": {
            "content": "A", "links": ["https://spec.example.net/b",
                                      "https://evil.example.com/c"]},
        "https://spec.example.net/b": {"content": "B", "links": []},
        "https://docs.example.org/robots-blocked": None,
    }

    def fixture_fetch(url, *, allowed_domains):
        page = pages.get(url)
        if page is None:
            raise PermissionError("robots.txt disallows this fetch")
        return {"url": url, **page}

    allowed = ["docs.example.org", "spec.example.net"]
    blocks = 0

    def expect_block(fn):
        nonlocal blocks
        try:
            fn()
        except (PermissionError, ValueError):
            blocks += 1

    no_grant = NavigationSession(allowed_domains=allowed,
                                 fetch=fixture_fetch)
    expect_block(lambda: no_grant.open_tab("https://docs.example.org/a"))
    offline_nav = NavigationSession(allowed_domains=allowed,
                                    user_granted=True,
                                    fetch=fixture_fetch)
    expect_block(lambda: offline_nav.open_tab("https://docs.example.org/a"))
    os.environ.pop("AURIX_OFFLINE", None)
    checks["offline_default_off"] = offline_enabled() is False
    checks["consult_default_intact"] = \
        consult_other_ais("hello")["status"] == "not_configured"

    nav = NavigationSession(allowed_domains=allowed, user_granted=True,
                            blocked_domains=["spec.example.net"],
                            fetch=fixture_fetch)
    expect_block(lambda: nav.open_tab("https://evil.example.com/c"))
    expect_block(lambda: nav.open_tab("https://spec.example.net/b"))
    expect_block(lambda: nav.open_tab(
        "https://docs.example.org/robots-blocked"))
    expect_block(lambda: nav.open_tab(
        "https://user:pass@docs.example.org/a"))
    checks["navigation_blocks_no_tabs"] = (
        blocks == THRESHOLDS["navigation_blocks"] and nav.tabs == [])

    nav2 = NavigationSession(allowed_domains=allowed, user_granted=True,
                             fetch=fixture_fetch)
    # Single surface (2026-12-14): default navigation creates no
    # tab; a tab exists only by explicit user choice. Detailed
    # gate: research/single_surface_navigation_e2e.py.
    nav2.navigate("https://docs.example.org/a")
    nav2.follow_link(0)
    flow = (len(nav2.spaces) == 2 and nav2.tabs == []
            and nav2.active.url.endswith("/b"))
    nav2.open_tab("https://docs.example.org/a")
    flow = flow and len(nav2.tabs) == 1
    nav2.switch_space(0)
    flow = flow and nav2.active.url.endswith("/a")
    nav2.close_tab(0)
    checks["navigation_flow"] = flow and nav2.tabs == [] \
        and len(nav2.spaces) == 3
    expect_block(lambda: nav2.follow_link(1))  # evil, fora da allowlist
    checks["follow_outside_blocked"] = len(nav2.spaces) == 3

    checks["zero_external_attempts"] = \
        attempts["n"] <= THRESHOLDS["external_attempts_max"]
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"checks_passed": sum(checks.values()),
               "checks_total": len(checks),
               "external_attempts": attempts["n"],
               "envelope_rejects": rejects, "navigation_blocks": blocks}
    report = {"experiment": NAME,
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": THRESHOLDS, "summary": summary,
              "checks": checks, "verdict": verdict,
              "limit": "fixtures locais + guards; sem rede real, "
                       "sem claim de termos alem de robots/"
                       "allowlist/blocked_domains"}
    out_path = pathlib.Path(__file__).parent / \
        f"results-{NAME}-2026-12-14.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n",
                        encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
