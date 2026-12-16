"""Superficie unica de navegacao (fixtures locais, sem rede real).

Visao (Lucas, 2026-12-14): internet unica/facil/versatil, sem a
separacao forcada de abas; aba so se o usuario quiser. Sites sao
espacos integrados numa superficie continua; aba e vista opcional
fixada por escolha explicita do usuario.

Gate fixado ANTES de implementar/rodar (2026-12-14), socket/DNS
contando tentativas externas==0. PASSOU iff todos os checks:
1. Default sem aba: navigate entre 2 sites (dominios distintos)
   -> 2 espacos, 0 abas, current no 2o; follow_link default idem.
2. Aba opcional: follow_link(as_tab=True) e open_tab explicito
   criam aba; switch_tab/switch_space movem o current;
   close_tab desfixa a aba mas MANTEM o espaco na superficie.
3. Guardas mantidas, estado intacto a cada recusa (6 recusas):
   sem grant, offline, dominio bloqueado, fora da allowlist,
   URL com credencial (userinfo), robots (fixture).
4. Tetos: max_spaces e max_tabs recusam sem mudar estado;
   indice/as_tab nao-bool recusados.
Sem claim alem de robots/allowlist/blocked; sem login/credencial.
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import sys
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
NAME = "single-surface-navigation"
THRESHOLDS = {"external_attempts_max": 0, "guard_blocks": 6,
              "default_tabs": 0, "fixed_before_running": "2026-12-14"}

PAGES = {
    "https://docs.example.org/a": {
        "content": "A", "links": ["https://spec.example.net/b",
                                  "https://evil.example.com/c"]},
    "https://spec.example.net/b": {
        "content": "B", "links": ["https://docs.example.org/a"]},
}


def fixture_fetch(url, *, allowed_domains):
    if url not in PAGES:
        raise PermissionError("robots.txt disallows this fetch")
    return {"url": url, **PAGES[url]}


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
    from aurix.peerweb import NavigationSession

    checks = {}
    allowed = ["docs.example.org", "spec.example.net"]
    nav = NavigationSession(allowed_domains=allowed, user_granted=True,
                            fetch=fixture_fetch)
    nav.navigate("https://docs.example.org/a")
    nav.follow_link(0)
    checks["default_no_tab"] = (
        len(nav.spaces) == 2 and len(nav.tabs) == THRESHOLDS["default_tabs"]
        and nav.current.url.endswith("/b") and nav.active is nav.current)
    nav.follow_link(0, as_tab=True)  # aba so por escolha explicita
    checks["tab_optional"] = (
        len(nav.spaces) == 3 and len(nav.tabs) == 1
        and nav.tabs[0].url.endswith("/a"))
    nav.switch_space(1)
    ok = nav.current.url.endswith("/b")
    nav.switch_tab(0)
    ok = ok and nav.current.url.endswith("/a")
    nav.close_tab(0)
    checks["close_tab_keeps_space"] = (
        ok and len(nav.tabs) == 0 and len(nav.spaces) == 3)

    blocks = 0

    def expect_block(fn, session):
        nonlocal blocks
        before = (len(session.spaces), len(session.tabs),
                  session.current.url if session.current else None)
        try:
            fn()
        except (PermissionError, ValueError):
            after = (len(session.spaces), len(session.tabs),
                     session.current.url if session.current else None)
            blocks += before == after

    no_grant = NavigationSession(allowed_domains=allowed,
                                 fetch=fixture_fetch)
    expect_block(lambda: no_grant.navigate("https://docs.example.org/a"),
                 no_grant)
    os.environ["AURIX_OFFLINE"] = "1"
    expect_block(lambda: nav.navigate("https://docs.example.org/a"), nav)
    os.environ.pop("AURIX_OFFLINE", None)
    guarded = NavigationSession(allowed_domains=allowed, user_granted=True,
                                blocked_domains=["spec.example.net"],
                                fetch=fixture_fetch)
    expect_block(lambda: guarded.navigate("https://spec.example.net/b"),
                 guarded)
    expect_block(lambda: nav.navigate("https://evil.example.com/c"), nav)
    expect_block(lambda: nav.navigate(
        "https://user:pass@docs.example.org/a"), nav)
    expect_block(lambda: nav.navigate(
        "https://docs.example.org/robots-blocked"), nav)
    checks["guards_state_intact"] = blocks == THRESHOLDS["guard_blocks"]

    capped = NavigationSession(allowed_domains=allowed, user_granted=True,
                               fetch=fixture_fetch, max_spaces=2,
                               max_tabs=1)
    capped.open_tab("https://docs.example.org/a")
    capped.navigate("https://spec.example.net/b")
    refusals = 0
    for fn in (lambda: capped.navigate("https://docs.example.org/a"),
               lambda: capped.switch_space(True),
               lambda: capped.navigate("https://docs.example.org/a",
                                       as_tab=1)):
        try:
            fn()
        except (PermissionError, ValueError):
            refusals += 1
    tab_capped = NavigationSession(allowed_domains=allowed,
                                   user_granted=True, fetch=fixture_fetch,
                                   max_tabs=1)
    tab_capped.open_tab("https://docs.example.org/a")
    try:
        tab_capped.open_tab("https://spec.example.net/b")
    except ValueError:
        refusals += 1
    checks["caps_and_types"] = (
        refusals == 4 and len(capped.spaces) == 2
        and len(capped.tabs) == 1 and len(tab_capped.spaces) == 1)
    checks["zero_external_attempts"] = \
        attempts["n"] <= THRESHOLDS["external_attempts_max"]

    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"name": NAME, "thresholds": THRESHOLDS, "checks": checks,
              "external_attempts": attempts["n"],
              "passed": verdict == "PASSOU",
              "ran_at": datetime.now(UTC).isoformat(),
              "limits": "fixtures locais; sem rede real nem claim alem "
                        "de robots/allowlist/blocked"}
    out = pathlib.Path(__file__).with_name(
        "results-single-surface-navigation-2026-12-14.json")
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
