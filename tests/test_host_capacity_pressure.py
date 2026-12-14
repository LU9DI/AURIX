"""Pressao de capacidade: confiavel despeja verificada; tombstone/
supersessao purgam registro antigo da propria chave."""
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

from aurix.acl import DTNNode, SecurityBoundary, make_bundle
from aurix.content_index import ContentIndex
from test_host import FIX


def doc(bid, key, body, created, forged=False):
    item = make_bundle(
        bundle_id=bid, source="fonte", destination="no-a",
        payload={"source": "fonte", "id": key, "title": "Doc",
                 "body": body, "links": []},
        now=created, attest=FIX.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def tomb(bid, key, created):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="no-a",
        payload={"source": "fonte", "id": key, "title": "",
                 "body": "", "links": [], "revoked": True},
        now=created, attest=FIX.attest)


def node(capacity=2):
    index = ContentIndex()
    return DTNNode("no-a", SecurityBoundary(FIX), index=index,
                   capacity=capacity), index


def test_trusted_evicts_oldest_unverified_only():
    acl, index = node()
    acl.receive(doc("f1", "d1", "forjtema forjalfa", 1000,
                    forged=True), now=1000)
    acl.receive(doc("f2", "d2", "forjtema forjalfa", 1000,
                    forged=True), now=1000)
    result = acl.receive(doc("v1", "d1", "novotema novoalfa", 1100),
                         now=1100)
    assert result["state"] == "aplicada" and result["evicted"] == 1
    assert acl.state_of("f1") is None
    assert acl.state_of("f2") == "verificada"
    assert acl.evicted_total == 1
    assert index.search("novotema")
    # Forjado nunca despeja.
    refused = acl.receive(doc("f3", "d3", "x y", 1200, forged=True),
                          now=1200)
    assert refused["state"] == "rejeitada"
    assert refused["reason"] == "capacidade"
    assert acl.counts()["aplicada"] == 1


def test_tombstone_and_supersede_under_pressure_purge_own_key():
    acl, index = node()
    acl.receive(doc("v1", "d1", "velhotema velhoalfa", 1000),
                now=1000)
    acl.receive(doc("w1", "d2", "outrotema outroalfa", 1000),
                now=1000)
    assert acl.receive(tomb("td", "d1", 500),
                       now=1500)["state"] == "rejeitada"
    assert index.search("velhotema")
    assert acl.receive(tomb("t1", "d1", 2000),
                       now=2000)["state"] == "revogada"
    assert acl.state_of("v1") is None  # purgado sob pressao
    assert acl.state_of("w1") == "aplicada"  # alheio intacto
    assert not index.search("velhotema")
    assert acl.receive(doc("vr", "d1", "velhotema velhoalfa", 1000),
                       now=2100)["state"] != "aplicada"
    acl2, index2 = node()
    acl2.receive(doc("v1", "d1", "velhotema velhoalfa", 1000),
                 now=1000)
    acl2.receive(doc("w1", "d2", "outrotema outroalfa", 1000),
                 now=1000)
    assert acl2.receive(doc("v2", "d1", "novotema novoalfa", 2000),
                        now=2000)["state"] == "aplicada"
    assert acl2.state_of("v1") is None
    assert index2.search("novotema") and not index2.search(
        "velhotema")
