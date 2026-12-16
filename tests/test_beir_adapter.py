"""BEIR adapter: frozen holdout, dedup, pooling, families.

Fixtures are tiny hand-written BEIR-shaped archives; they exercise
conversion and protocol arithmetic, not ranking quality. The real
NFCorpus measurement is recorded in docs/BEIR_NFCORPUS_HOLDOUT.md
and reproduced by downloading the official archive -- the dataset
is never vendored into this repository.
"""

import hashlib
import json
import zipfile

import pytest

from aurix.evaluation.beir import (
    behaviour_family,
    dedup_queries,
    document_behaviour_duplicates,
    evaluate_holdout,
    frozen_holdout,
    holdout_digest,
    beir_zip_to_manifest,
)
from aurix.evaluation.corpus_loader import load_real_corpus

_SPEC = {
    "dataset": "fixture",
    "source": "BEIR fixture",
    "source_url": "https://example.org/fixture.zip",
    "license": "CC-BY-SA-4.0",
    "published_md5": "",  # filled by _archive
}


def _archive(tmp_path, *, grade=2, corpus=None, qrels=None):
    corpus = corpus or [
        {"_id": "d1", "title": "vacina guia",
         "text": "vacina prevencao saude vacina"},
        {"_id": "d2", "title": "solar guia",
         "text": "energia solar painel rede"},
        {"_id": "d3", "title": "vacina guia",
         "text": "vacina prevencao saude vacina"},
    ]
    queries = [
        {"_id": "q1", "text": "vacina saude"},
        {"_id": "q2", "text": "saude vacina vacina"},
        {"_id": "q3", "text": "energia solar"},
    ]
    qrels = qrels if qrels is not None else [
        ("q1", "d1", grade), ("q1", "d3", 1),
        ("q2", "d1", grade), ("q3", "d2", grade)]
    path = tmp_path / "fixture.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "fixture/corpus.jsonl",
            "\n".join(json.dumps(doc) for doc in corpus))
        archive.writestr(
            "fixture/queries.jsonl",
            "\n".join(json.dumps(query) for query in queries))
        archive.writestr(
            "fixture/qrels/test.tsv",
            "query-id\tcorpus-id\tscore\n" + "\n".join(
                f"{q}\t{d}\t{g}" for q, d, g in qrels))
    spec = dict(_SPEC)
    spec["published_md5"] = hashlib.md5(path.read_bytes()).hexdigest()
    return path, spec


def test_frozen_holdout_is_deterministic_and_results_blind():
    ids = [f"q{i}" for i in range(50)]
    first = frozen_holdout(ids, size=20)
    assert first == frozen_holdout(list(reversed(ids)), size=20)
    assert len(first) == 20 and set(first) <= set(ids)
    assert holdout_digest(first) == holdout_digest(
        list(reversed(first)))
    with pytest.raises(ValueError):
        frozen_holdout(ids, size=51)


def test_behavioural_dedup_keeps_first_and_never_merges_qrels():
    queries = [
        {"id": "q2", "query": "saude vacina vacina",
         "qrels": {"d2": 2}},
        {"id": "q1", "query": "vacina saude", "qrels": {"d1": 2}},
        {"id": "q3", "query": "energia solar", "qrels": {"d3": 2}},
    ]
    kept, removed = dedup_queries(queries)
    assert [item["id"] for item in kept] == ["q1", "q3"]
    assert removed == ["q2"]
    # The representative keeps only its own judgments.
    assert kept[0]["qrels"] == {"d1": 2}


def test_document_duplicates_counted_not_removed():
    entries = [
        {"title": "a b", "body": "c c"},
        {"title": "b a", "body": "c c"},
        {"title": "a", "body": "d"},
    ]
    report = document_behaviour_duplicates(entries)
    assert report == {"documents": 3,
                      "unique_behaviour_signatures": 2,
                      "duplicate_documents": 1}


def test_behaviour_family_buckets():
    assert behaviour_family(0, 7) == "empty/5+tok"
    assert behaviour_family(3, 2) == "1-9/1-2tok"
    assert behaviour_family(50, 4) == "10-99/3-4tok"
    assert behaviour_family(100, 1) == "100+/1-2tok"


def test_conversion_loads_through_fail_closed_loader(tmp_path):
    path, spec = _archive(tmp_path)
    manifest, report = beir_zip_to_manifest(
        path, retrieved="2026-12-16", spec=spec, holdout_size=3)
    assert report["documents"] == 3
    assert report["split_queries"] == 3
    # q1/q2 are behavioural duplicates: one measured, one counted.
    assert report["queries_measured"] == 2
    assert len(report["dedup_removed_query_ids"]) == 1
    assert report["document_behaviour"]["duplicate_documents"] == 1
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    index, queries, provenance = load_real_corpus(manifest_path)
    assert len(index) == 3 and len(queries) == 2
    assert provenance["license"] == "CC-BY-SA-4.0"
    # Conversion and loading change no default ordering.
    assert index.search("vacina saude") == index.search(
        "vacina saude", ranking="current")


def test_conversion_refuses_wrong_md5_and_bad_grade(tmp_path):
    path, spec = _archive(tmp_path)
    bad_spec = dict(spec, published_md5="0" * 32)
    with pytest.raises(ValueError, match="MD5"):
        beir_zip_to_manifest(path, retrieved="2026-12-16",
                             spec=bad_spec, holdout_size=3)
    path, spec = _archive(tmp_path, grade=3)
    with pytest.raises(ValueError, match="grade"):
        beir_zip_to_manifest(path, retrieved="2026-12-16",
                             spec=spec, holdout_size=3)


def test_evaluate_holdout_reports_pooling_families_and_gate(tmp_path):
    path, spec = _archive(tmp_path)
    manifest, report = beir_zip_to_manifest(
        path, retrieved="2026-12-16", spec=spec, holdout_size=3)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    index, _queries, _provenance = load_real_corpus(manifest_path)
    kept_ids = [qid for qid in report["holdout_query_ids"]
                if qid not in report["dedup_removed_query_ids"]]
    queries = [{"id": qid, "query": item["query"],
                "qrels": item["qrels"]}
               for qid, item in zip(kept_ids, manifest["queries"])]
    result = evaluate_holdout(index, queries)
    assert result["queries"] == 2 and result["documents"] == 3
    assert result["pooling"]["queries"] == 2
    assert result["pooling"]["empty_pools"] == 0
    assert sum(family["queries"]
               for family in result["families"].values()) == 2
    # A 3-document fixture can never meet the pre-registered gate.
    assert result["bm25_promotion_gate"]["gate_met"] is False
    assert result["promotion_decision"].startswith("maintainer")


def test_reserved_complement_is_exact_disjoint_complement():
    from aurix.evaluation.beir import reserved_complement
    ids = [f"q{i}" for i in range(50)]
    holdout = frozen_holdout(ids, size=20)
    reserved = reserved_complement(ids, holdout_size=20)
    assert len(reserved) == 30
    assert not set(reserved) & set(holdout)
    assert sorted(reserved + holdout) == sorted(ids)
    assert reserved == reserved_complement(
        list(reversed(ids)), holdout_size=20)
    with pytest.raises(ValueError):
        reserved_complement(ids, holdout_size=50)


def test_reserved_selection_keeps_full_denominator(tmp_path):
    path, spec = _archive(tmp_path)
    manifest, report = beir_zip_to_manifest(
        path, retrieved="2026-12-16", spec=spec, holdout_size=1,
        selection="reserved")
    assert report["selection"] == "reserved"
    assert report["selected_size"] == 2  # 3 split - 1 holdout
    assert report["queries_measured"] == 2
    assert report["dedup_removed_query_ids"] == []
    assert not set(report["selected_query_ids"]) & set(
        report["holdout_query_ids"])
    assert len(manifest["queries"]) == 2
    with pytest.raises(ValueError, match="selection"):
        beir_zip_to_manifest(path, retrieved="2026-12-16", spec=spec,
                             holdout_size=1, selection="tuning")
