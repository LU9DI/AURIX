"""Fault-injection gate (docs/FAULT_INJECTION.md).

CI green is the evidence: every declared scenario must pass, the
evidence manifest hash must be reproducible, and the two
fail-closed fixes the harness exposed (non-UTF-8-encodable text
mutating the index before raising; orphan postings crashing
search) are pinned directly, not only through the harness.
"""

import json

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.fault_injection import evaluate


def test_fault_injection_manifest_all_scenarios_pass():
    manifest = evaluate()
    assert manifest["kind"] == "aurix-fault-injection-evidence"
    assert manifest["synthetic"] is True
    assert manifest["scenario_count"] == len(manifest["scenarios"])
    assert manifest["scenario_count"] >= 15
    names = [s["name"] for s in manifest["scenarios"]]
    assert len(names) == len(set(names))
    failed = [s for s in manifest["scenarios"] if not s["passed"]]
    assert failed == []
    assert manifest["passed"] == manifest["scenario_count"]
    assert manifest["failed"] == 0


def test_fault_injection_manifest_hash_reproducible():
    first, second = evaluate(), evaluate()
    assert first["results_sha256"] == second["results_sha256"]
    assert first["scenarios"] == second["scenarios"]
    json.dumps(first)  # manifest is plain JSON evidence


def _idx():
    idx = ContentIndex()
    idx.register("web", "a1", title="Redes peer offline",
                 body="peer rede")
    idx.register("web", "a2", title="Guia", body="peer offline")
    return idx


def test_surrogate_text_refused_without_mutation():
    idx = _idx()
    before = idx.entries()
    with pytest.raises(ValueError):
        idx.register("web", "bad", title="t", body="x \ud800 y")
    with pytest.raises(ValueError):
        idx.replace("web", "a1", title="t \udfff", body="b")
    batch = {"version": 1, "entries": [
        {"source": "novo", "id": "n1", "title": "bom",
         "body": "bom", "links": []},
        {"source": "novo", "id": "n2", "title": "ruim",
         "body": "\ud800", "links": []}]}
    with pytest.raises(ValueError):
        idx.import_manifest(json.dumps(batch))
    assert idx.entries() == before
    assert idx.get("novo", "n1") is None
    assert [h["id"] for h in idx.search("peer offline")] == \
        ["a1", "a2"]


def test_orphan_posting_degrades_without_crash_or_ghost():
    idx = _idx()
    baseline = idx.search("peer offline")
    idx._postings["peer"][("web", "ghost")] = 999_999
    idx._postings["fantasma"] = {("web", "ghost"): 999_999}
    assert idx.search("peer offline") == baseline
    assert idx.search("fantasma") == []
    assert idx.search("fantasma", candidates="and") == []
    relaxed = idx.search("fantasma peer")
    assert relaxed and all(h["id"] != "ghost" for h in relaxed)
    assert idx.vocabulary_report("fantasma")["status"] == "all_oov"
    suggestions = idx.suggest_terms("fantasna")
    assert all(s["term"] != "fantasma"
               for s in suggestions.get("fantasna", []))
