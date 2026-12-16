"""Restart conjunto surface+brain pelo contrato de host.

Envelope unico com checksum ligando o par: restore valida as
duas metades antes de aplicar qualquer uma (tudo ou nada,
fail-closed). Falha nao deixa estado parcial, nao liga rede,
nao troca braco e nao ecoa conteudo/segredo do snapshot.
"""
import copy
import hashlib
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import Arm, OfflineBrain

NOW = 1_700_000_000
SECRET = "sk-segredo-que-nao-pode-ecoar"


def _host(online=True, host="aegis"):
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer offline",
                 body="conteudo web navegavel peer offline",
                 links=["a2"])
    idx.register("web", "a2", title="Segundo",
                 body="outro conteudo local navegavel", links=[])
    seen = []

    def arm_handler(query):
        seen.append(query)
        return "fotossintese plantas luz energia oxigenio"

    brain = OfflineBrain(
        index=idx, online=online,
        arms=[Arm("busca", "online", arm_handler)])
    return HostContract.from_index(idx, host=host, brain=brain), seen


def _ok(host, **req):
    reply = host.handle({"version": 1, **req})
    assert reply["ok"], reply
    json.dumps(reply)
    return reply["result"]


def _err(host, **req):
    reply = host.handle({"version": 1, **req})
    assert not reply["ok"], reply
    assert SECRET not in json.dumps(reply)
    return reply["error"]["code"]


def _rechecksum(snap):
    snap["checksum"] = hashlib.sha256(json.dumps(
        {k: v for k, v in snap.items() if k != "checksum"},
        sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
    return snap


def _populated():
    """Host com aba aberta, cache aprendido e pending sanitizado."""
    host, seen = _host()
    _ok(host, op="open", id="web--a1")
    _ok(host, op="open", id="web--a2", as_tab=True)
    _ok(host, op="ask", now=NOW,
        query="fotossintese plantas contato lucas@exemplo.com")
    host.brain.online = False  # operador desliga: fila pending
    _ok(host, op="ask", now=NOW,
        query="assunto desconhecido contato lucas@exemplo.com")
    return host, seen


def _fingerprint(host):
    return (_ok(host, op="state"),
            _ok(host, op="cache_stats"),
            _ok(host, op="pending_queue"))


def test_restart_roundtrip_restores_both_offline():
    host, _ = _populated()
    snap = _ok(host, op="restart_snapshot")["snapshot"]
    assert set(snap) == {"version", "kind", "surface", "brain",
                         "checksum"}
    blob = json.dumps(snap)
    assert "@" not in blob and "lucas" not in blob
    assert "online" not in snap and "arms" not in snap

    host2, seen2 = _host(online=True)  # restart: host novo
    out = _ok(host2, op="restart_restore", snapshot=snap)
    assert out["restored"] is True and out["online"] is False
    assert out["state"]["tabs"] == ["web--a2"]
    assert out["state"]["current"] == "web--a2"
    assert out["cache"]["docs"] >= 1 and out["pending"] == 1
    # Braco e do operador, nao do snapshot; nada saiu na rede.
    assert [a.name for a in host2.brain.arms] == ["busca"]
    assert seen2 == []
    ans = _ok(host2, op="ask", now=NOW + 1,
              query="fotossintese plantas energia")
    assert ans["status"] == "ok" and ans["outbound"] is False
    assert seen2 == []


def test_corrupt_brain_half_changes_nothing():
    host, _ = _populated()
    snap = _ok(host, op="restart_snapshot")["snapshot"]

    host2, seen2 = _host(online=True)
    _ok(host2, op="open", id="web--a1")
    before, brain_before = _fingerprint(host2), host2.brain
    bad = copy.deepcopy(snap)
    bad["brain"]["pending"] = ["pergunta adulterada"]
    assert _err(host2, op="restart_restore", snapshot=bad) \
        == "invalid"
    assert _fingerprint(host2) == before
    assert host2.brain is brain_before and host2.brain.online
    assert seen2 == []


def test_corrupt_surface_half_changes_nothing():
    host, _ = _populated()
    snap = _ok(host, op="restart_snapshot")["snapshot"]

    host2, seen2 = _host(online=True)
    _ok(host2, op="open", id="web--a1")
    before, brain_before = _fingerprint(host2), host2.brain
    bad = copy.deepcopy(snap)
    bad["surface"]["spaces"] = [{"id": "web--fantasma",
                                 "tab": False}]
    bad["surface"]["current_index"] = 0
    bad["surface"]["history"] = [0]
    bad["surface"]["history_pos"] = 0
    _rechecksum(bad)  # checksum ok: quem reprova e a validacao
    assert _err(host2, op="restart_restore", snapshot=bad) \
        == "invalid"
    # Brain valido NAO foi aplicado: nada de metade restaurada.
    assert _fingerprint(host2) == before
    assert host2.brain is brain_before and host2.brain.online
    assert seen2 == []


def test_mismatched_pair_and_extra_fields_rejected():
    host, _ = _populated()
    snap = _ok(host, op="restart_snapshot")["snapshot"]
    other, _ = _host()
    _ok(other, op="open", id="web--a1")
    other_snap = _ok(other, op="restart_snapshot")["snapshot"]

    host2, _ = _host(online=True)
    before = _fingerprint(host2)
    mixed = copy.deepcopy(snap)
    mixed["surface"] = other_snap["surface"]  # par trocado
    assert _err(host2, op="restart_restore", snapshot=mixed) \
        == "invalid"
    for extra in ({"online": True}, {"arms": []},
                  {"api_key": SECRET}):
        bad = _rechecksum({**copy.deepcopy(snap), **extra})
        assert _err(host2, op="restart_restore", snapshot=bad) \
            == "invalid"
    assert _fingerprint(host2) == before
    assert host2.brain.online  # snapshot nao liga/desliga rede


def test_incompatible_envelope_and_host_rejected():
    host, _ = _populated()
    snap = _ok(host, op="restart_snapshot")["snapshot"]
    host2, _ = _host()
    before = _fingerprint(host2)
    for mutate in (
            lambda s: s.update(version=2),
            lambda s: s.update(kind="outro-formato"),
            lambda s: s["brain"].update(kind="outro-cerebro"),
            lambda s: s["surface"].update(interface_version=99),
            lambda s: s.pop("brain")):
        bad = copy.deepcopy(snap)
        mutate(bad)
        if "checksum" in bad and set(bad) == set(snap):
            _rechecksum(bad)
        assert _err(host2, op="restart_restore", snapshot=bad) \
            == "invalid"
    # Snapshot de outro host nao restaura aqui.
    host3, _ = _host(host="outro")
    assert _err(host3, op="restart_restore", snapshot=snap) \
        == "invalid"
    assert _fingerprint(host2) == before


def test_external_url_in_surface_refused_brain_untouched():
    host, _ = _populated()
    snap = _ok(host, op="restart_snapshot")["snapshot"]
    host2, seen2 = _host(online=True)
    before, brain_before = _fingerprint(host2), host2.brain
    bad = copy.deepcopy(snap)
    bad["surface"]["spaces"] = [
        {"id": "https://exemplo.com/x", "tab": False}]
    bad["surface"]["current_index"] = 0
    bad["surface"]["history"] = [0]
    bad["surface"]["history_pos"] = 0
    _rechecksum(bad)
    assert _err(host2, op="restart_restore", snapshot=bad) \
        == "external_url_refused"
    assert _fingerprint(host2) == before
    assert host2.brain is brain_before and seen2 == []


def test_restart_requires_brain_and_schema_lists_ops():
    idx = ContentIndex()
    idx.register("web", "a1", title="T", body="corpo local",
                 links=[])
    host = HostContract.from_index(idx, host="aegis")
    assert _err(host, op="restart_snapshot") \
        == "brain_unavailable"
    assert _err(host, op="restart_restore", snapshot={}) \
        == "brain_unavailable"
    ops = contract_schema()["ops"]
    assert ops["restart_snapshot"]["fields"] == []
    assert ops["restart_restore"]["required"] == ["snapshot"]
