"""Supersessao: so confiavel+mesma fonte+created_at maior troca."""
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

from aurix.acl import make_bundle
from aurix.content_index import ContentIndex
from test_host import FIX, make

import pytest


def doc(bid, body, created, source="fonte"):
    return make_bundle(
        bundle_id=bid, source=source, destination="no-a",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc",
                 "body": body, "links": []},
        now=created, attest=FIX.attest)


def test_newer_same_source_supersedes_older_and_equal_do_not():
    host, _, _ = make()
    assert host.receive_bundle(
        doc("v1", "velhotema velhoalfa", 1000), now=1000)["state"] \
        == "aplicada"
    assert host.receive_bundle(
        doc("v2", "novotema novoalfa", 2000), now=2000)["state"] \
        == "aplicada"
    assert host.acl.state_of("v1") == "confiavel"
    assert host.ask("novotema novoalfa", now=2000)["status"] == "ok"
    assert host.ask("velhotema velhoalfa", now=2000)["status"] != "ok"
    assert host.receive_bundle(
        doc("vd", "baixotema baixoalfa", 1500), now=2500)["state"] \
        == "confiavel"
    assert host.receive_bundle(
        doc("ve", "igualtema igualalfa", 2000), now=2600)["state"] \
        == "confiavel"
    assert host.ask("novotema novoalfa", now=2600)["status"] == "ok"


def test_index_replace_removes_old_terms_and_refuses_missing():
    index = ContentIndex()
    index.register("fonte", "doc-0", title="Doc",
                   body="velhotema velhoalfa", links=[])
    index.replace("fonte", "doc-0", title="Doc",
                  body="novotema novoalfa", links=[])
    assert index.search("velhotema") == []
    assert index.search("novotema")[0]["id"] == "doc-0"
    with pytest.raises(ValueError):
        index.replace("fonte", "ausente", title="X", body="y",
                      links=[])
