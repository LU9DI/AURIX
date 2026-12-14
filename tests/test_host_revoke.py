"""Revogacao: so confiavel+mesma fonte+created_at maior revoga."""
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

from aurix.acl import bundle_digest, make_bundle
from aurix.content_index import ContentIndex
from test_host import FIX, make

import pytest


def doc(bid, body, created):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="no-a",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc",
                 "body": body, "links": []},
        now=created, attest=FIX.attest)


def tomb(bid, created):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="no-a",
        payload={"source": "fonte", "id": "doc-0", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=created, attest=FIX.attest)


def test_tombstone_revokes_guards_replay_and_newer_reapplies():
    host, _, _ = make()
    assert host.receive_bundle(
        doc("v1", "velhotema velhoalfa", 1000), now=1000)["state"] \
        == "aplicada"
    assert host.receive_bundle(tomb("t0", 500), now=1500)["state"] \
        == "confiavel"  # downgrade nao revoga
    assert host.receive_bundle(tomb("t1", 2000), now=2000)["state"] \
        == "revogada"
    assert host.acl.state_of("v1") == "revogada"
    assert host.ask("velhotema velhoalfa", now=2000)["status"] != "ok"
    assert host.receive_bundle(
        doc("vr", "velhotema velhoalfa", 1000), now=2500)["state"] \
        == "confiavel"  # guarda anti-replay
    assert host.receive_bundle(
        doc("v2", "novotema novoalfa", 3000), now=3000)["state"] \
        == "aplicada"
    assert host.ask("novotema novoalfa", now=3000)["status"] == "ok"


def test_malformed_tombstone_rejected_and_index_remove():
    host, _, _ = make()
    host.receive_bundle(doc("v1", "velhotema velhoalfa", 1000),
                        now=1000)
    bad = tomb("tb", 2000)
    bad["payload"]["body"] = "x"
    bad["digest"] = bundle_digest(bad)
    bad["attestation"] = {"kind": "fixture",
                          "value": FIX.attest("fonte", bad["digest"])}
    assert host.receive_bundle(bad, now=2000)["state"] == "rejeitada"
    assert host.ask("velhotema velhoalfa", now=2000)["status"] == "ok"
    index = ContentIndex()
    index.register("fonte", "doc-0", title="Doc",
                   body="velhotema velhoalfa", links=[])
    index.remove("fonte", "doc-0")
    assert index.search("velhotema") == []
    with pytest.raises(ValueError):
        index.remove("fonte", "doc-0")
