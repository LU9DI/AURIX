"""Contrato de host: ativar espaco/aba existente (2026-12-15).

Antes o host (AEGIS) abria/pinava/fechava, mas clicar numa aba
existente nao tinha op: `open` sempre duplicava o espaco e
`pin_tab` nao focava. switch_space/switch_tab ativam sem
duplicar, back volta, indice invalido nao muda estado, e
state.current_index desambigua duplicatas do mesmo id.
Historico tem teto = limite do restore (snapshot sempre volta).
"""
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.peerweb import EmbeddedSurface


def _host() -> HostContract:
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web", links=["a2"])
    idx.register("web", "a2", title="Cache local",
                 body="respostas aprendidas")
    idx.register("peer", "a1", title="Peer copia",
                 body="conteudo peer")
    return HostContract.from_index(idx, host="aegis")


def _ok(host, **req):
    reply = host.handle({"version": 1, **req})
    assert reply["ok"], reply
    json.dumps(reply)
    return reply["result"]


def test_switch_space_and_tab_without_duplicating():
    host = _host()
    _ok(host, op="open", id="web--a1", as_tab=True)
    _ok(host, op="open", id="web--a2")
    state = _ok(host, op="open", id="peer--a1", as_tab=True)
    assert state["current_index"] == 2
    assert state["tabs"] == ["web--a1", "peer--a1"]
    # Clique na primeira aba: ativa o espaco 0, sem duplicar.
    state = _ok(host, op="switch_tab", index=0)
    assert (state["current"], state["current_index"]) == \
        ("web--a1", 0)
    assert len(state["spaces"]) == 3
    # Back volta ao espaco anterior ao switch; forward refaz.
    assert _ok(host, op="back")["current"] == "peer--a1"
    assert _ok(host, op="forward")["current"] == "web--a1"
    state = _ok(host, op="switch_space", index=1)
    assert state["current"] == "web--a2"
    # Switch p/ o atual e no-op: nao polui o historico.
    _ok(host, op="switch_space", index=1)
    assert _ok(host, op="back")["current"] == "web--a1"


def test_switch_fail_closed_no_state_change():
    host = _host()
    _ok(host, op="open", id="web--a1")
    before = _ok(host, op="state")
    for req in ({"op": "switch_space", "index": 9},
                {"op": "switch_space", "index": -1},
                {"op": "switch_space", "index": True},
                {"op": "switch_space", "index": "0"},
                {"op": "switch_tab", "index": 0},  # sem aba pinada
                {"op": "switch_tab"},
                {"op": "switch_space", "index": 0, "extra": 1}):
        reply = host.handle({"version": 1, **req})
        assert not reply["ok"], req
    assert _ok(host, op="state") == before
    ops = contract_schema()["ops"]
    assert ops["switch_space"]["required"] == ["index"]
    assert ops["switch_tab"]["required"] == ["index"]


def test_current_index_disambiguates_duplicate_ids():
    host = _host()
    _ok(host, op="open", id="web--a1")
    state = _ok(host, op="open", id="web--a1")  # duplicata
    assert state["current_index"] == 1
    state = _ok(host, op="switch_space", index=0)
    assert state["current"] == "web--a1"
    assert state["current_index"] == 0
    # Snapshot/restore preserva qual copia esta ativa.
    snap = _ok(host, op="snapshot")
    _ok(host, op="switch_space", index=1)
    assert _ok(host, op="restore", snapshot=snap)[
        "current_index"] == 0


def test_history_cap_keeps_snapshot_restorable():
    surface = EmbeddedSurface(content={
        "a": {"title": "A", "body": "alpha", "links": []},
        "b": {"title": "B", "body": "beta", "links": []}})
    surface.open("a")
    surface.open("b")
    for i in range(1200):  # switch nao cria espaco, so historico
        surface.switch_space(i % 2)
    assert len(surface.spaces) == 2
    snap = surface.snapshot()
    assert len(snap["history"]) <= 1000
    surface.restore(snap)  # nao levanta: teto == limite restore
    assert surface.current is not None
