"""Restart ACL + cerebro: sem reaplicar, forjado rebaixa, pending limpo."""
import copy
import hashlib
import json

import pytest

from aurix.acl import (DTNNode, FixtureProvenanceVerifier,
                       SecurityBoundary, make_bundle)
from aurix.content_index import ContentIndex
from aurix.offline_brain import Arm, OfflineBrain

FIX = FixtureProvenanceVerifier({"fonte": b"fixture"})


def _bundle(dest="no-a", ttl=86400):
    return make_bundle(
        bundle_id="b-1", source="fonte", destination=dest,
        payload={"source": "fonte", "id": "d-1", "title": "T",
                 "body": "vulcao magma conteudo", "links": []},
        now=100, ttl_seconds=ttl, attest=FIX.attest)


def _rechecksum(state):
    state = {k: v for k, v in state.items() if k != "checksum"}
    state["checksum"] = hashlib.sha256(json.dumps(
        state, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
    return state


def test_acl_restore_never_reapplies_and_forged_claim_downgrades():
    hits = []
    node = DTNNode("no-a", SecurityBoundary(FIX),
                   sink=lambda p: hits.append(p) or True)
    node.receive(_bundle(), now=100)
    snap = node.snapshot_state()
    again = []
    restored = DTNNode.restore_state(
        copy.deepcopy(snap), boundary=SecurityBoundary(FIX), now=110,
        sink=lambda p: again.append(p) or True)
    assert restored.state_of("b-1") == "aplicada" and again == []
    forged = copy.deepcopy(snap)
    forged["records"][0]["bundle"]["attestation"] = {
        "kind": "fixture", "value": "0" * 64}
    restored = DTNNode.restore_state(
        _rechecksum(forged), boundary=SecurityBoundary(FIX), now=110,
        sink=lambda p: again.append(p) or True)
    assert restored.state_of("b-1") == "verificada" and again == []


def test_acl_restore_expired_pending_vs_applied_and_tamper():
    pending = DTNNode("no-a", SecurityBoundary(), index=ContentIndex())
    pending.receive(_bundle(ttl=60), now=100)
    restored = DTNNode.restore_state(
        pending.snapshot_state(), boundary=SecurityBoundary(FIX),
        now=1000, index=ContentIndex())
    assert restored.state_of("b-1") == "expirada"
    applied = DTNNode("no-a", SecurityBoundary(FIX),
                      index=ContentIndex())
    applied.receive(_bundle(ttl=60), now=100)
    restored = DTNNode.restore_state(
        applied.snapshot_state(), boundary=SecurityBoundary(FIX),
        now=1000, index=ContentIndex())
    assert restored.state_of("b-1") == "aplicada"
    bad = applied.snapshot_state()
    bad["records"][0]["custody"] = ["outro"]
    with pytest.raises(ValueError):
        DTNNode.restore_state(_rechecksum(bad),
                              boundary=SecurityBoundary(FIX), now=110,
                              index=ContentIndex())


def test_brain_restore_offline_pending_sanitized():
    arm = Arm("busca", "online", lambda q: f"<p>{q} resposta</p>")
    brain = OfflineBrain(arms=[arm], online=True)
    assert brain.ask("vulcao magma", now=1)["status"] == "ok"
    brain.online = False
    assert brain.ask("oceano profundo pessoa@exemplo.com",
                     now=2)["status"] == "sem_cache_offline"
    assert brain.ask("oceano senha=abc123", now=2)["status"] == \
        "bloqueado_privacidade"
    assert brain.pending == ["oceano profundo [redigido]"]
    restored = OfflineBrain.restore_state(brain.snapshot_state(),
                                          arms=[arm])
    assert restored.online is False
    assert restored.ask("magma vulcao", now=3)["status"] == "ok"
    assert restored.pending == brain.pending
    bad = brain.snapshot_state()
    bad["pending"] = ["senha=abc123 oceano"]
    with pytest.raises(ValueError):
        OfflineBrain.restore_state(_rechecksum(bad), arms=[arm])
