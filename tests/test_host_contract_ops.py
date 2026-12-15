"""Contrato de host alem do basico (2026-12-15): jornada completa
so pelo contrato -- search devolve open_id utilizavel verbatim
(antes o host tinha que adivinhar a qualificacao source--id, e
ids locais iguais em fontes distintas colidiam), pin/close/
prefetch alcancaveis, tudo fail-closed sem mudar estado.
"""
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema


def _host() -> HostContract:
    idx = ContentIndex()
    # Mesmo id local "a1" em duas fontes: so open_id desambigua.
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel", links=["a2"])
    idx.register("web", "a2", title="Cache local",
                 body="respostas aprendidas")
    idx.register("peer", "a1", title="Peer offline copia",
                 body="conteudo peer navegavel")
    return HostContract.from_index(idx, host="aegis")


def _ok(host, **req):
    reply = host.handle({"version": 1, **req})
    assert reply["ok"], reply
    json.dumps(reply)
    return reply["result"]


def test_search_open_id_roundtrip_disambiguates_sources():
    host = _host()
    hits = _ok(host, op="search", query="peer offline")
    assert {h["open_id"] for h in hits} == {"web--a1", "peer--a1"}
    assert {h["id"] for h in hits} == {"a1"}  # id local colide
    for hit in hits:
        state = _ok(host, op="open", id=hit["open_id"])
        assert state["current"] == hit["open_id"]
        body = state["spaces"][-1]["body"]
        assert hit["source"] in body  # abriu a fonte certa


def test_full_host_journey_pin_prefetch_close():
    host = _host()
    hit = _ok(host, op="search", query="peer offline")[0]
    _ok(host, op="open", id="web--a1")
    stats = _ok(host, op="prefetch")
    assert stats["added"] >= 1 and stats["cache_size"] >= 1
    state = _ok(host, op="follow_link", index=0)
    assert state["current"] == "web--a2"
    # Prefetch acertou: abrir o link contou hit de cache.
    assert _ok(host, op="prefetch")["prefetch_hits"] >= 1
    state = _ok(host, op="pin_tab", id=hit["open_id"]
                if hit["open_id"] == "web--a1" else "web--a1")
    assert state["tabs"] == ["web--a1"]
    state = _ok(host, op="close_tab", index=0)
    assert state["tabs"] == [] and len(state["spaces"]) == 2
    state = _ok(host, op="close_space", index=1)
    assert [s["id"] for s in state["spaces"]] == ["web--a1"]
    assert state["current"] == "web--a1"


def test_new_ops_fail_closed_no_state_change():
    host = _host()
    _ok(host, op="open", id="web--a1")
    before = _ok(host, op="state")
    bad = [
        ({"op": "pin_tab", "id": "https://example.com"},
         "external_url_refused"),
        ({"op": "pin_tab", "id": "web--nope"}, "not_found"),
        ({"op": "pin_tab"}, "invalid_request"),
        ({"op": "close_space", "index": 9}, "not_found"),
        ({"op": "close_space", "index": True}, "not_found"),
        ({"op": "close_tab", "index": 0}, "not_found"),
        ({"op": "prefetch", "limit": 0}, "invalid"),
        ({"op": "prefetch", "limit": 999}, "invalid"),
        ({"op": "prefetch", "limit": "16"}, "invalid"),
        ({"op": "prefetch", "extra": 1}, "invalid_request"),
    ]
    for req, code in bad:
        reply = host.handle({"version": 1, **req})
        assert not reply["ok"] and reply["error"]["code"] == code, req
    assert _ok(host, op="state") == before


def test_schema_advertises_new_ops():
    ops = contract_schema()["ops"]
    for op in ("pin_tab", "close_space", "close_tab", "prefetch"):
        assert op in ops
    assert ops["pin_tab"]["required"] == ["id"]
    assert ops["prefetch"]["required"] == []
