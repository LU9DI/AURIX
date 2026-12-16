"""Hardening offline/peer/navegacao ciclo 2 (fixtures locais).

Gate fixado ANTES de implementar (2026-12-14), socket/DNS contando
tentativas externas==0, default intacto (sem env=offline off):
1. Envelope estrito de tipos: version=True/"1", message_id/sender
   nao-str, kind nao-str -> ValueError (nunca TypeError/aceite).
2. Reply de message_id 64 chars: id valido <=64, deterministico.
3. LocalPeerNode: allowed_senders opt-in recusa remetente fora;
   replay (mesmo sender+message_id) recusado; dedup limitado
   (<=1024 ids retidos apos 1100 pings distintos).
4. Navegacao: query/fragment com chave de credencial
   (api_key/token/password/secret/authorization/cookie, caixa
   qualquer) recusada sem mudar abas; teto de abas (default 20,
   21a recusada sem mudar estado); conteudo/link armazenados
   limitados (<=200000 chars, <=200 links); indice bool recusado.
5. Offline: URL loopback com whitespace/controle/backslash
   recusada (divergencia de parser, fail-closed); loopback limpo
   e default sem env intactos.
PASSOU iff tudo. Sem rede real, sem credencial, sem claim de
termos alem de robots/allowlist/blocked_domains.
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import sys
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
NAME = "offline-peer-web-hardening"
THRESHOLDS = {"external_attempts_max": 0, "envelope_type_rejects": 5,
              "credential_url_rejects": 4, "max_tabs": 20,
              "max_content": 200000, "max_links": 200,
              "dedup_cap": 1024, "fixed_before_running": "2026-12-14"}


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

    os.environ.pop("AURIX_OFFLINE", None)
    from aurix.offline import assert_network_allowed, offline_enabled
    from aurix.peerweb import LocalPeerNode, NavigationSession, PeerEnvelope
    from aurix.providers.structured import StructuredProvider

    checks = {"default_off": offline_enabled() is False}
    base = {"version": 1, "message_id": "m1", "sender": "a",
            "kind": "ping", "body": ""}
    rejects = 0
    for bad in ({**base, "version": True}, {**base, "version": "1"},
                {**base, "message_id": 123}, {**base, "sender": None},
                {**base, "kind": 7}):
        try:
            PeerEnvelope.from_dict(bad)
        except ValueError:
            rejects += 1
        except Exception:
            pass
    checks["envelope_type_rejects"] = rejects == 5

    node = LocalPeerNode("b", StructuredProvider(),
                         allowed_senders=["a"])
    long_env = PeerEnvelope(message_id="x" * 64, sender="a",
                            kind="ping", body="")
    reply = node.handle(long_env)
    checks["reply_id_bounded"] = len(reply.message_id) <= 64
    checks["reply_id_deterministic"] = (
        LocalPeerNode("b", StructuredProvider()).handle(
            long_env).message_id == reply.message_id)
    try:
        node.handle(PeerEnvelope(message_id="m9", sender="mallory",
                                 kind="ping", body=""))
        checks["sender_allowlist"] = False
    except PermissionError:
        checks["sender_allowlist"] = True
    env = PeerEnvelope(message_id="m1", sender="a", kind="ping", body="")
    node.handle(env)
    try:
        node.handle(env)
        checks["replay_refused"] = False
    except ValueError:
        checks["replay_refused"] = True
    for i in range(1100):
        node.handle(PeerEnvelope(message_id=f"p{i}", sender="a",
                                 kind="ping", body=""))
    checks["dedup_bounded"] = len(node._seen) <= 1024

    def fetch(url, *, allowed_domains):
        return {"content": "x" * 300000,
                "links": [f"https://docs.example.org/{i}"
                          for i in range(300)]}

    nav = NavigationSession(allowed_domains=["docs.example.org"],
                            user_granted=True, fetch=fetch)
    cred_rejects = 0
    for url in ("https://docs.example.org/a?api_key=s",
                "https://docs.example.org/a?TOKEN=s",
                "https://docs.example.org/a?x=1&password=s",
                "https://docs.example.org/a#secret=s"):
        try:
            nav.open_tab(url)
        except ValueError:
            cred_rejects += 1
    checks["credential_url_rejects"] = cred_rejects == 4 and not nav.tabs
    tab = nav.open_tab("https://docs.example.org/a")
    checks["content_capped"] = len(tab.content) <= 200000
    checks["links_capped"] = len(tab.links) <= 200
    for _ in range(19):
        nav.open_tab("https://docs.example.org/a")
    try:
        nav.open_tab("https://docs.example.org/a")
        checks["tab_cap"] = False
    except ValueError:
        checks["tab_cap"] = len(nav.tabs) == 20
    try:
        nav.switch_tab(True)
        checks["bool_index_refused"] = False
    except ValueError:
        checks["bool_index_refused"] = True

    os.environ["AURIX_OFFLINE"] = "1"
    checks["clean_loopback_ok"] = True
    assert_network_allowed("http://localhost:11434/api/chat")
    div_rejects = 0
    for url in ("http://local host:11434/", "http://localhost\\@evil.com/",
                "http://localhost\t@evil.com/"):
        try:
            assert_network_allowed(url)
        except PermissionError:
            div_rejects += 1
    checks["parser_divergence_refused"] = div_rejects == 3
    os.environ.pop("AURIX_OFFLINE", None)
    checks["external_attempts_zero"] = attempts["n"] == 0

    passed = all(checks.values())
    report = {"name": NAME, "thresholds": THRESHOLDS, "checks": checks,
              "external_attempts": attempts["n"], "passed": passed,
              "ran_at": datetime.now(UTC).isoformat(),
              "limits": "fixtures locais; sem rede real nem claim de "
                        "termos alem de robots/allowlist/blocked"}
    out = pathlib.Path(__file__).with_name(
        "results-offline-peer-web-hardening-2026-12-14.json")
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
