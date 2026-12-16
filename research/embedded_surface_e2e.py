"""Componente embutivel Aurix (lado Aurix; fixtures locais).

Visao final (Lucas, 2026-12-14): o Aurix nao so faz parte da
internet, deve ser a propria internet, com todo o conteudo
disponivel dentro dele. [Correcao Lucas 2026-12-14: Aurix contem/indexa/navega todo conteudo disponivel, nao so AEGIS; AEGIS e uma superficie integrada/host.] Integracao por
interface/componente embutivel, SEM compartilhar codigo entre
projetos sem decisao nova dele: o host (ex.: AEGIS) embute o
componente pela interface publica e renderiza o estado; nenhum
codigo do AEGIS entra aqui e nenhum daqui e copiado para la.

Gate fixado ANTES de implementar/rodar (2026-12-14), socket/DNS
contando tentativas externas==0, AURIX_OFFLINE=1 durante todo o
gate. PASSOU iff todos os checks:
1. Interface: describe() expoe nome/versao/capacidades estaveis
   (superficie unica, aba opcional, offline local) em dict JSON.
2. Conteudo dentro: navegar 3 conteudos locais registrados
   (open + follow_link) numa superficie unica, 0 abas default;
   aba so com pin explicito; estado JSON serializavel/bounded.
3. Fail-closed: URL externa http(s), id desconhecido e id com
   forma de credencial recusados (3 recusas), estado intacto;
   nenhum fetch de rede existe no componente.
Sem rede real; "todo conteudo" e visao, nao claim: aqui so o
conteudo local registrado no fixture.
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import sys
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
NAME = "embedded-surface"
THRESHOLDS = {"external_attempts_max": 0, "refusals": 3,
              "default_tabs": 0, "fixed_before_running": "2026-12-14"}

CONTENT = {
    "inicio": {"title": "Inicio", "body": "bem-vindo",
               "links": ["docs", "sobre"]},
    "docs": {"title": "Docs", "body": "documentacao",
             "links": ["sobre"]},
    "sobre": {"title": "Sobre", "body": "aurix", "links": []},
}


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

    os.environ["AURIX_OFFLINE"] = "1"  # offline local, sem rede
    from aurix.peerweb import EmbeddedSurface

    checks = {}
    surface = EmbeddedSurface(content=CONTENT)
    info = surface.describe()
    checks["interface"] = (
        info["component"] == "aurix-surface"
        and info["interface_version"] == 1
        # Errata 2026-12-14: capabilities grew (prefetch/back-forward/
        # snapshot/close-space); interface contract is a superset of
        # the originally fixed three, not exact equality.
        and {"single-surface", "optional-tab",
             "offline-local-content"} <= set(info["capabilities"])
        and json.loads(json.dumps(info)) == info)
    surface.open("inicio")
    surface.follow_link(0)
    surface.follow_link(0)
    state = surface.state()
    checks["content_inside_no_tab"] = (
        [s["id"] for s in state["spaces"]] == ["inicio", "docs", "sobre"]
        and state["tabs"] == [] and state["current"] == "sobre"
        and json.loads(json.dumps(state)) == state)
    surface.pin_tab("docs")
    checks["tab_optional_pin"] = surface.state()["tabs"] == ["docs"]

    refusals = 0
    for bad in ("https://example.com/x", "nao-existe", "api_key=segredo"):
        before = surface.state()
        try:
            surface.open(bad)
        except (PermissionError, ValueError):
            refusals += surface.state() == before
    checks["fail_closed"] = refusals == THRESHOLDS["refusals"]
    checks["zero_external_attempts"] = \
        attempts["n"] <= THRESHOLDS["external_attempts_max"]

    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"name": NAME, "thresholds": THRESHOLDS, "checks": checks,
              "external_attempts": attempts["n"],
              "passed": verdict == "PASSOU",
              "ran_at": datetime.now(UTC).isoformat(),
              "limits": "fixtures locais offline; visao de conteudo "
                        "total nao e claim; integracao AEGIS so por "
                        "interface, sem compartilhar codigo"}
    out = pathlib.Path(__file__).with_name(
        "results-embedded-surface-2026-12-14.json")
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
