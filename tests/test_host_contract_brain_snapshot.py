"""Persistencia do cerebro pelo contrato de host (2026-12-15):
host guarda brain_snapshot e restaura apos restart sem tocar em
internos. Snapshot = cache aprendido + pending sanitizado, sem
historico de saidas/online/bracos; restore revalida fail-closed,
comeca offline e mantem config do operador. cache_stats expoe
contadores de egress (auditoria) sem as consultas.
"""
import copy
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import Arm, OfflineBrain

NOW = 1_700_000_000


def _host(online=True):
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel peer offline",
                 links=[])
    seen = []

    def arm_handler(query):
        seen.append(query)
        return "fotossintese plantas luz energia oxigenio"

    brain = OfflineBrain(
        index=idx, online=online,
        arms=[Arm("busca", "online", arm_handler)])
    return HostContract.from_index(idx, host="aegis", brain=brain), \
        brain, seen


def _ok(host, **req):
    reply = host.handle({"version": 1, **req})
    assert reply["ok"], reply
    json.dumps(reply)
    return reply["result"]


def test_snapshot_restore_roundtrip_survives_restart_offline():
    host, _brain, seen = _host()
    _ok(host, op="ask", now=NOW,
        query="fotossintese plantas contato lucas@exemplo.com")
    assert len(seen) == 1
    stats = _ok(host, op="cache_stats")
    assert stats["outbound"] == 1 and stats["outbound_dropped"] == 0

    snap = _ok(host, op="brain_snapshot")["snapshot"]
    blob = json.dumps(snap)
    assert "@" not in blob and "lucas" not in blob
    assert "outbound" not in snap and "online" not in snap
    assert "arms" not in snap

    # Restart simulado: host novo, cerebro vazio, mesmo indice.
    host2, _brain2, seen2 = _host()
    out = _ok(host2, op="brain_restore", snapshot=snap)
    assert out["restored"] is True and out["online"] is False
    assert out["cache"]["docs"] == 1
    # Cache restaurado responde offline, zero egress novo.
    ans = _ok(host2, op="ask", now=NOW + 1,
              query="fotossintese plantas energia")
    assert ans["status"] == "ok" and ans["outbound"] is False
    assert seen2 == []


def test_restore_preserves_pending_sanitized_and_operator_arms():
    host, _brain, _seen = _host(online=False)
    _ok(host, op="ask", now=NOW,
        query="fotossintese plantas contato lucas@exemplo.com")
    snap = _ok(host, op="brain_snapshot")["snapshot"]
    host2, brain2, seen2 = _host(online=True)
    out = _ok(host2, op="brain_restore", snapshot=snap)
    assert out["pending"] == 1 and out["online"] is False
    queue = _ok(host2, op="pending_queue")["pending"]
    assert "@" not in queue[0] and "lucas" not in queue[0]
    # Bracos do operador preservados (nao vieram do snapshot).
    assert [a.name for a in host2.brain.arms] == ["busca"]
    assert host2.brain.index is brain2.index
    assert seen2 == []


def test_restore_tampered_fail_closed_no_state_change():
    host, brain, seen = _host()
    _ok(host, op="ask", now=NOW, query="fotossintese plantas")
    snap = _ok(host, op="brain_snapshot")["snapshot"]
    before = _ok(host, op="cache_stats")

    tampered = copy.deepcopy(snap)
    tampered["pending"] = ["senha=abc123xyz99"]
    injected = copy.deepcopy(snap)
    injected["online"] = True  # campo extra: nunca liga rede
    for bad in (tampered, injected, {}, [], "x", None, 42):
        reply = host.handle({"version": 1, "op": "brain_restore",
                             "snapshot": bad})
        assert not reply["ok"], bad
        assert reply["error"]["code"] == "invalid", reply
    assert host.brain is brain  # cerebro atual intacto
    assert _ok(host, op="cache_stats") == before
    assert len(seen) == 1


def test_snapshot_ops_without_brain_and_schema():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer", body="peer offline")
    host = HostContract.from_index(idx, host="aegis")
    for req in ({"op": "brain_snapshot"},
                {"op": "brain_restore", "snapshot": {}}):
        reply = host.handle({"version": 1, **req})
        assert not reply["ok"]
        assert reply["error"]["code"] == "brain_unavailable", req
    schema = contract_schema()
    assert schema["ops"]["brain_snapshot"]["required"] == []
    assert schema["ops"]["brain_restore"]["required"] == ["snapshot"]
