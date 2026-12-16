"""Corpus intake hardening: consent, privacy, split, BM25 gate.

Fixtures are tiny hand-written manifests / metric dicts that
exercise refusals and gate arithmetic; they are NOT a real corpus
and measure no ranking quality. A legitimate corpus (official
source or maintainer consent, independent qrels) is still the
maintainer's to supply -- see docs/RANKING_IDF_DECISION.md.
"""

import copy
import json

import pytest

from aurix.evaluation.corpus_loader import (
    MIN_GATE_DOCUMENTS,
    MIN_GATE_QUERIES,
    corpus_digest,
    evaluate_real_corpus,
    load_real_corpus,
    promotion_gate,
    split_queries,
)


def _manifest():
    entries = [
        {"source": "fixture", "id": "doc-a", "title": "vacina guia",
         "body": "vacina prevencao saude publica", "links": []},
        {"source": "fixture", "id": "doc-b", "title": "solar guia",
         "body": "energia solar painel rede", "links": []},
    ]
    queries = [{"query": "vacina saude",
                "qrels": {"doc-a": 2, "doc-b": 0}}]
    return {
        "version": 1, "kind": "aurix-real-corpus",
        "provenance": {
            "source": "fixture-dataset",
            "source_url": "https://example.org/dataset",
            "license": "CC-BY-4.0", "retrieved": "2026-12-01",
            "held_out": True, "qrels_independent": True},
        "sha256": corpus_digest(entries, queries),
        "entries": entries, "queries": queries}


def _write(tmp_path, manifest):
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def _redigest(manifest):
    manifest["sha256"] = corpus_digest(manifest["entries"],
                                       manifest["queries"])
    return manifest


def test_maintainer_owned_consent_loads_without_public_url(tmp_path):
    manifest = _manifest()
    manifest["provenance"].update(
        consent_basis="maintainer-owned",
        license="LicenseRef-Maintainer-Owned",
        source_url="local:maintainer-supplied")
    index, queries, provenance = load_real_corpus(
        _write(tmp_path, manifest))
    assert len(index) == 2 and len(queries) == 1
    assert provenance["consent_basis"] == "maintainer-owned"
    # Loading a private corpus still changes no default ordering.
    assert index.search("vacina saude") == \
        index.search("vacina saude", ranking="current")


@pytest.mark.parametrize("update", [
    # Consent/license mismatches blur provenance: refuse whole.
    {"consent_basis": "maintainer-owned", "license": "CC-BY-4.0"},
    {"consent_basis": "explicit-consent",
     "license": "LicenseRef-Maintainer-Owned"},
    {"consent_basis": "public-license",
     "license": "LicenseRef-Explicit-Consent"},
    {"consent_basis": "verbal-ok"},
    # Local source is only for declared private consent.
    {"source_url": "local:maintainer-supplied"},
    {"consent_basis": "explicit-consent",
     "license": "LicenseRef-Explicit-Consent",
     "source_url": "http://example.org/dataset"},
])
def test_consent_mismatch_refused(tmp_path, update):
    manifest = _manifest()
    manifest["provenance"].update(update)
    with pytest.raises(ValueError):
        load_real_corpus(_write(tmp_path, manifest))


@pytest.mark.parametrize("field,value", [
    ("body", "contato pessoa@exemplo.com sobre vacina"),
    ("body", "documento 123.456.789-09 vacina"),
    ("title", "chave sk-abcdefghijklmnopqrstuvwx"),
    ("body", "mirror https://user:pass@example.org/x vacina"),
])
def test_privacy_scan_refuses_without_echoing(tmp_path, field, value):
    manifest = _manifest()
    manifest["entries"][0][field] = value
    _redigest(manifest)
    with pytest.raises(ValueError) as excinfo:
        load_real_corpus(_write(tmp_path, manifest))
    assert "privacy scan" in str(excinfo.value)
    assert value.split()[-1] not in str(excinfo.value)


def test_privacy_scan_covers_query_text(tmp_path):
    manifest = _manifest()
    manifest["queries"][0]["query"] = "vacina pessoa@exemplo.com"
    _redigest(manifest)
    with pytest.raises(ValueError, match="privacy scan"):
        load_real_corpus(_write(tmp_path, manifest))


def _queries(n):
    return [{"query": f"consulta numero {i} vacina",
             "qrels": {"doc-a": 2}} for i in range(n)]


def test_split_is_deterministic_disjoint_and_order_free():
    queries = _queries(100)
    first = split_queries(queries)
    assert first == split_queries(list(reversed(queries))) or (
        {q["query"] for q in first["held_out"]}
        == {q["query"] for q in
            split_queries(list(reversed(queries)))["held_out"]})
    dev = {q["query"] for q in first["dev"]}
    held = {q["query"] for q in first["held_out"]}
    assert dev.isdisjoint(held)
    assert dev | held == {q["query"] for q in queries}
    assert 5 <= len(held) <= 60  # hash bucketing, ~30% expected


def test_split_refuses_duplicates_and_bad_fraction():
    dup = _queries(10) + [{"query": "  Consulta   numero 0 vacina ",
                           "qrels": {"doc-a": 1}}]
    with pytest.raises(ValueError, match="leak"):
        split_queries(dup)
    with pytest.raises(ValueError):
        split_queries(_queries(10), held_out_fraction=0.9)
    with pytest.raises(ValueError):
        split_queries(_queries(1))


def _metrics(**overrides):
    metrics = {
        "current": {"ndcg10": 0.80, "mrr": 0.70, "top1_grade2": 30},
        "bm25": {"ndcg10": 0.83, "mrr": 0.71, "top1_grade2": 31},
        "bm25_vs_current_ndcg10": {"wins": 20, "losses": 8, "ties": 22},
        # Criterion 4 evidence is required fail-closed by the gate.
        "bm25_vs_current_criterion4": {"same_result_set": True,
                                       "latency_not_regressed": True},
    }
    metrics.update(overrides)
    return metrics


def test_gate_met_only_at_registered_size_and_gain():
    gate = promotion_gate(_metrics(), documents=MIN_GATE_DOCUMENTS,
                          queries=MIN_GATE_QUERIES)
    assert gate["gate_met"] is True
    assert gate["candidate"] == "bm25"
    assert gate["promotion_decision"].startswith("maintainer")
    # Same delta on a tiny corpus is anecdote, not evidence.
    small = promotion_gate(_metrics(), documents=10, queries=5)
    assert small["gate_met"] is False
    assert small["criteria"]["enough_held_out_queries"] is False
    assert small["criteria"]["enough_documents"] is False


@pytest.mark.parametrize("metrics", [
    _metrics(bm25={"ndcg10": 0.805, "mrr": 0.71, "top1_grade2": 31}),
    _metrics(bm25_vs_current_ndcg10={"wins": 8, "losses": 20,
                                     "ties": 22}),
    _metrics(bm25={"ndcg10": 0.83, "mrr": 0.60, "top1_grade2": 31}),
    _metrics(bm25={"ndcg10": 0.83, "mrr": 0.71, "top1_grade2": 10}),
])
def test_gate_refuses_weak_or_regressing_candidate(metrics):
    gate = promotion_gate(metrics, documents=MIN_GATE_DOCUMENTS,
                          queries=MIN_GATE_QUERIES)
    assert gate["gate_met"] is False


def test_gate_rejects_malformed_input():
    with pytest.raises(ValueError):
        promotion_gate({}, documents=200, queries=50)
    with pytest.raises(ValueError):
        promotion_gate(_metrics(), documents=200, queries=50,
                       candidate="current")


def test_evaluate_report_carries_bm25_gate(tmp_path):
    report = evaluate_real_corpus(_write(tmp_path, _manifest()))
    gate = report["bm25_promotion_gate"]
    assert gate["candidate"] == "bm25"
    # Tiny fixture can never meet the registered minimum size.
    assert gate["gate_met"] is False
    assert gate["criteria"]["enough_held_out_queries"] is False
    assert report["promotion_decision"].startswith("maintainer")
    # Legacy idf criteria reporting is unchanged.
    assert set(report["pre_registered_criteria_2_3"]) == {
        "ndcg10_gain_at_least_0.01", "more_wins_than_losses",
        "mrr_not_worse_than_0.005", "top1_not_worse_than_0.005"}


def test_copy_of_manifest_still_refused_when_tampered(tmp_path):
    manifest = copy.deepcopy(_manifest())
    manifest["entries"][0]["body"] = "tampered"
    with pytest.raises(ValueError):
        load_real_corpus(_write(tmp_path, manifest))
