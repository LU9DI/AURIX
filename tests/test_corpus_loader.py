"""Fail-closed real-corpus loader (docs/RANKING_IDF_DECISION.md).

Fixtures here are tiny hand-written manifests that exercise the
loader's refusals; they are NOT a real corpus and measure no
ranking quality. A legitimate corpus (official source, verified
licence, independent qrels) is still the maintainer's to supply.
"""

import copy
import json

import pytest

from aurix.evaluation.corpus_loader import (
    corpus_digest,
    evaluate_real_corpus,
    load_real_corpus,
)


def _manifest():
    entries = [
        {"source": "fixture", "id": "doc-a", "title": "vacina guia",
         "body": "vacina prevencao saude publica", "links": []},
        {"source": "fixture", "id": "doc-b", "title": "solar guia",
         "body": "energia solar painel rede", "links": []},
        {"source": "fixture", "id": "doc-c", "title": "saude guia",
         "body": "saude vacina hospital clinica", "links": []},
    ]
    queries = [{"query": "vacina saude",
                "qrels": {"doc-a": 2, "doc-c": 1, "doc-b": 0}}]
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


def test_valid_manifest_loads_and_evaluates(tmp_path):
    path = _write(tmp_path, _manifest())
    index, queries, provenance = load_real_corpus(path)
    assert len(index) == 3 and len(queries) == 1
    assert provenance["license"] == "CC-BY-4.0"
    # Default ordering untouched by loading/evaluating.
    assert index.search("vacina saude") == \
        index.search("vacina saude", ranking="current")
    report = evaluate_real_corpus(path)
    assert report["documents"] == 3 and report["queries"] == 1
    assert report["metrics"]["current"]["queries"] == 1
    assert set(report["pre_registered_criteria_2_3"]) == {
        "ndcg10_gain_at_least_0.01", "more_wins_than_losses",
        "mrr_not_worse_than_0.005", "top1_not_worse_than_0.005"}
    assert report["promotion_decision"].startswith("maintainer")


@pytest.mark.parametrize("mutate", [
    # Tampered payload after the manifest digest was computed.
    lambda m: m["entries"][0].update(body="tampered vacina saude"),
    lambda m: m["queries"][0]["qrels"].update({"doc-b": 2}),
    # Provenance refusals.
    lambda m: m["provenance"].update(license="Proprietary"),
    lambda m: m["provenance"].update(license="CC-BY-NC-4.0"),
    lambda m: m["provenance"].update(source_url="http://x.org/d"),
    lambda m: m["provenance"].update(
        source_url="https://user:pass@example.org/d"),
    lambda m: m["provenance"].update(source="  "),
    lambda m: m["provenance"].update(retrieved="2999-01-01"),
    lambda m: m["provenance"].update(retrieved="not-a-date"),
    lambda m: m["provenance"].update(held_out=False),
    lambda m: m["provenance"].update(qrels_independent=False),
    lambda m: m["provenance"].pop("license"),
    lambda m: m.update(extra_field=1),
    lambda m: m.update(kind="synthetic-corpus"),
    lambda m: m.update(sha256="XYZ"),
])
def test_manifest_refused_whole(tmp_path, mutate):
    manifest = _manifest()
    mutate(manifest)
    with pytest.raises(ValueError):
        load_real_corpus(_write(tmp_path, manifest))


@pytest.mark.parametrize("mutate", [
    # Payload faults re-digested, so only semantic checks can catch
    # them (checksum alone must not bless a malformed corpus).
    lambda m: m["queries"][0]["qrels"].update({"doc-zzz": 2}),
    lambda m: m["queries"][0]["qrels"].update({"doc-a": 3}),
    lambda m: m["queries"][0]["qrels"].update({"doc-a": True}),
    lambda m: m["queries"][0].update(
        qrels={"doc-a": 0, "doc-b": 0}),
    lambda m: m.update(queries=[]),
    lambda m: m["entries"].append(
        {"source": "other", "id": "doc-a", "title": "dup",
         "body": "dup", "links": []}),
    lambda m: m["entries"][0].update(api_key="nope"),
    lambda m: m["entries"][0].update(unknown="field"),
    lambda m: m["entries"][0].pop("body"),
    lambda m: m.update(entries=[]),
])
def test_redigested_malformed_payload_refused(tmp_path, mutate):
    manifest = _redigest(copy.deepcopy(_manifest()))
    mutate(manifest)
    _redigest(manifest)
    with pytest.raises(ValueError):
        load_real_corpus(_write(tmp_path, manifest))


def test_non_json_and_oversized_refused(tmp_path):
    path = tmp_path / "corpus.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        load_real_corpus(path)
