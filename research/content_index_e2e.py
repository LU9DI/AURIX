"""Indice de conteudo do Aurix (fixtures locais, offline).

Correcao Lucas 2026-12-14: o Aurix contem/indexa/navega todo o
conteudo disponivel da internet (visao, nao claim); o AEGIS e uma
superficie integrada/host entre outros, nao o contenedor nem o
escopo do conteudo. Sem compartilhar codigo com AEGIS.

Gate fixado ANTES de implementar/rodar (2026-12-14), socket/DNS
contando tentativas externas==0, AURIX_OFFLINE=1. PASSOU iff:
1. Indice multi-fonte: 12 entradas de 3 fontes registradas;
   duplicata (fonte,id) e entrada invalida recusadas (2).
2. Busca: consulta 2 termos retorna exatamente os 3 ids esperados
   (AND), titulo ranqueia antes de corpo, limite respeitado,
   consulta vazia retorna [].
3. Peer: manifesto exportado viaja em PeerEnvelope (<=12000) e
   importa em indice novo com busca identica; manifesto com campo
   credencial recusado; conflito na importacao recusado sem
   mutacao parcial.
4. Superficies: duas EmbeddedSurface sobre o mesmo indice (hosts
   distintos, ex. aegis e outro) navegam independentes, 0 abas
   default; URL externa recusada (1), estado intacto.
Sem rede; "todo conteudo" e visao: aqui so fixture local.
"""
from __future__ import annotations
import json
import os
import pathlib
import socket
import sys
from datetime import UTC, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ["AURIX_OFFLINE"] = "1"
NAME = "content-index"
THRESHOLDS = {"external_attempts_max": 0, "entries": 12, "sources": 3,
              "search_hits": 3, "refusals": 5,
              "fixed_before_running": "2026-12-14"}
FIXTURE = [
    ("web", "a1", "Redes peer offline", "peer rede sem centro", []),
    ("web", "a2", "Guia de rede", "peer offline na pratica peer", ["a1"]),
    ("web", "a3", "Culinaria", "receita de bolo", []),
    ("docs", "d1", "Peer offline protocolo", "envelope peer", ["d2"]),
    ("docs", "d2", "Superficie unica", "sem abas forcadas", []),
    ("docs", "d3", "Indice", "busca local", []),
    ("peer-x", "p1", "Notas", "peer offline notas do peer", []),
    ("peer-x", "p2", "Outro", "nada aqui", []),
    ("peer-x", "p3", "Mais", "conteudo qualquer", []),
    ("web", "a4", "Extra um", "texto", []),
    ("docs", "d4", "Extra dois", "texto", []),
    ("peer-x", "p4", "Extra tres", "texto", []),
]
# AND peer+offline: a1(titulo), d1(titulo), a2(corpo), p1(corpo) = 4;
# limite 3 -> top3 com titulos primeiro.
EXPECTED_TOP3 = [("web", "a1"), ("docs", "d1"), ("web", "a2")]

def main():
    attempts = {"n": 0}
    def blocked(*a, **k):
        attempts["n"] += 1
        raise AssertionError("external network")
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
        stub.HTTPError = stub.ConnectError = type("HTTPError", (Exception,), {})
        sys.modules["httpx"] = stub
    from aurix.content_index import ContentIndex
    from aurix.peerweb import EmbeddedSurface, PeerEnvelope
    checks, refusals = {}, 0
    idx = ContentIndex()
    for src, cid, title, body, links in FIXTURE:
        idx.register(src, cid, title=title, body=body, links=links)
    checks["entries_sources"] = (len(idx) == 12
                                 and idx.sources() == ["docs", "peer-x", "web"])
    for bad in [lambda: idx.register("web", "a1", title="x", body="y"),
                lambda: idx.register("web", "bad id!", title="x", body="y")]:
        try:
            bad()
        except ValueError:
            refusals += 1
    hits = idx.search("peer offline", limit=3)
    checks["search_top3"] = [(h["source"], h["id"]) for h in hits] == EXPECTED_TOP3
    checks["search_limit_empty"] = (len(idx.search("peer", limit=2)) == 2
                                    and idx.search("  ") == []
                                    and idx.search("inexistente") == [])
    manifest = idx.export_manifest()
    env = PeerEnvelope(message_id="m1", sender="peer-x", kind="consult",
                       body=manifest)
    idx2 = ContentIndex()
    idx2.import_manifest(PeerEnvelope.from_dict(env.to_dict()).body)
    checks["peer_roundtrip"] = (
        [(h["source"], h["id"]) for h in idx2.search("peer offline", limit=3)]
        == EXPECTED_TOP3 and len(idx2) == 12)
    evil = json.loads(manifest)
    evil["entries"][0]["api_key"] = "x"
    conflict = json.loads(manifest)
    conflict["entries"] = [dict(conflict["entries"][0], body="mudado"),
                           {"source": "novo", "id": "n1", "title": "t",
                            "body": "b", "links": []}]
    for bad in [lambda: ContentIndex().import_manifest(json.dumps(evil)),
                lambda: idx.import_manifest(json.dumps(conflict))]:
        try:
            bad()
        except ValueError:
            refusals += 1
    checks["no_partial_mutation"] = len(idx) == 12 and "novo" not in idx.sources()
    s_aegis = EmbeddedSurface.from_index(idx, host="aegis")
    s_other = EmbeddedSurface.from_index(idx, host="outro-host")
    s_aegis.open("web--a1")
    s_aegis.follow_link(0) if False else None
    s_other.open("docs--d1")
    checks["surfaces_independent"] = (
        s_aegis.state()["current"] == "web--a1"
        and s_other.state()["current"] == "docs--d1"
        and s_aegis.state()["tabs"] == [] and s_other.state()["tabs"] == []
        and s_aegis.describe()["host"] == "aegis"
        and s_other.describe()["host"] == "outro-host")
    before = s_aegis.state()
    try:
        s_aegis.open("https://example.com/x")
    except PermissionError:
        refusals += 1
    checks["external_refused_state_intact"] = s_aegis.state() == before
    checks["refusals"] = refusals == THRESHOLDS["refusals"]
    checks["external_attempts"] = attempts["n"] == 0
    passed = all(checks.values())
    out = {"name": NAME, "thresholds": THRESHOLDS, "checks": checks,
           "refusals": refusals, "external_attempts": attempts["n"],
           "verdict": "PASSOU" if passed else "FALHOU",
           "ran_at": datetime.now(UTC).isoformat()}
    p = pathlib.Path(__file__).with_name("results-content-index-2026-12-14.json")
    p.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out))
    return 0 if passed else 1

if __name__ == "__main__":
    raise SystemExit(main())
