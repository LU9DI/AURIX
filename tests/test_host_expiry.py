"""Manutencao explicita: vencido poda, aplicada/pending ficam."""
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

import pytest

from aurix.acl import DTNNode, FixtureProvenanceVerifier, SecurityBoundary, make_bundle
from aurix.offline_brain import OfflineBrain, SemanticCache

FIX = FixtureProvenanceVerifier({"fonte": b"fixture-expiry"})


def bundle(i, dest, forged=False):
    item = make_bundle(
        bundle_id=f"b-{i}", source="fonte", destination=dest,
        payload={"source": "fonte", "id": f"d-{i}", "title": f"T{i}",
                 "body": f"tema{i} conteudo", "links": []},
        now=1000, ttl_seconds=100, attest=FIX.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def test_acl_sweep_keeps_applied_and_frees_capacity():
    node = DTNNode("no-a", SecurityBoundary(FIX), capacity=3)
    assert node.receive(bundle(0, "no-a"), now=1000)["state"] \
        == "confiavel"  # sem indice/sink: nao aplica
    assert node.receive(bundle(1, "outro"), now=1000)["state"] \
        == "confiavel"
    assert node.receive(bundle(2, "no-a", forged=True),
                        now=1000)["state"] == "verificada"
    assert node.expire_sweep(now=1100)["purged"] == 0  # limite exato
    out = node.expire_sweep(now=1101)
    assert out == {"expired": 3, "purged": 3, "kept_aplicada": 0}
    assert node.receive(bundle(1, "outro"), now=1101)["state"] \
        == "expirada"
    assert node.state_of("b-1") is None  # replay nao rearmazena


def test_cache_sweep_and_invalid_now():
    cache = SemanticCache(ttl_seconds=100, capacity=2)
    cache.learn(title="rio", body="rio azul", source="s", now=1000)
    brain = OfflineBrain(cache=cache)
    brain.pending.append("pergunta rio")
    assert brain.expire_sweep(now=1100) == 0
    assert brain.expire_sweep(now=1101) == 1
    assert brain.pending == ["pergunta rio"]
    for bad in (True, -1, "x", 1.5):
        with pytest.raises(ValueError):
            cache.expire_sweep(now=bad)
