"""Cross-domain BEIR holdout plumbing (FiQA/ArguAna), synthetic only.

No real dataset is downloaded or measured here: the one-shot
protocol lives in docs/BEIR_FIQA_ARGUANA_HOLDOUT.md and these tests
pin the mechanics it relies on -- opt-in index capacity with the
default bound unchanged, MD5-verified full-corpus loading, absent
qrel documents kept in the denominator, BEIR self-document
exclusion, and binary-qrel MRR (grade>=1, no fake grade-2 zero).
"""

import hashlib
import json
import zipfile

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.beir import load_beir_zip, relaxed_report


def _zip(tmp_path, docs, queries, qrels, dataset="toy"):
    path = tmp_path / f"{dataset}.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            f"{dataset}/corpus.jsonl",
            "\n".join(json.dumps(d) for d in docs))
        archive.writestr(
            f"{dataset}/queries.jsonl",
            "\n".join(json.dumps(q) for q in queries))
        archive.writestr(
            f"{dataset}/qrels/test.tsv",
            "query-id\tcorpus-id\tscore\n" + "\n".join(
                f"{q}\t{d}\t{g}" for q, d, g in qrels))
    spec = {"dataset": dataset,
            "published_md5": hashlib.md5(path.read_bytes()).hexdigest()}
    return path, spec


def test_default_capacity_bound_unchanged_and_opt_in_bounded():
    idx = ContentIndex()
    assert idx.max_entries == 10000
    for bad in (0, -1, 200001, True, "100", 1.5):
        with pytest.raises(ValueError, match="max_entries"):
            ContentIndex(max_entries=bad)
    small = ContentIndex(max_entries=2)
    small.register("s", "a", title="", body="alpha")
    small.register("s", "b", title="", body="beta")
    with pytest.raises(ValueError, match="limit reached"):
        small.register("s", "c", title="", body="gamma")
    # Clone/import paths honour the instance bound, not the default.
    with pytest.raises(ValueError, match="limit reached"):
        small.import_manifest(json.dumps({"version": 1, "entries": [
            {"source": "s", "id": "c", "title": "", "body": "gamma",
             "links": []}]}))
    assert len(small) == 2


def test_opt_in_capacity_indexes_beyond_default(tmp_path):
    idx = ContentIndex(max_entries=10001)
    for i in range(10001):
        idx.register("s", f"d{i}", title="", body=f"term{i % 50} comum")
    assert len(idx) == 10001
    assert idx.search("term7 comum", limit=5)
    saved = tmp_path / "index.json"
    idx.save_to(saved)
    clone = ContentIndex(max_entries=10001)
    assert clone.load_from(saved) == 10001
    with pytest.raises(ValueError, match="invalid index file"):
        ContentIndex().load_from(saved)


def test_load_beir_zip_full_corpus_absent_qrel_kept(tmp_path):
    docs = [{"_id": "d1", "title": "", "text": "vacina saude publica"},
            {"_id": "q1", "title": "", "text": "vacina saude argumento"},
            {"_id": "d2", "title": "", "text": "painel solar energia"}]
    queries = [{"_id": "q1", "text": "vacina saude"},
               {"_id": "q2", "text": "painel inexistente"}]
    # q2's only relevant document is absent from the corpus: kept,
    # counted, unretrievable -- never dropped or repaired.
    qrels = [("q1", "d1", 1), ("q2", "ghost", 1)]
    path, spec = _zip(tmp_path, docs, queries, qrels)
    index, measured, report = load_beir_zip(path, spec=spec)
    assert len(index) == 3
    assert [q["id"] for q in measured] == ["q1", "q2"]
    assert report["absent_qrel_documents"] == 1
    assert report["self_document_queries"] == 1
    assert report["queries_measured"] == 2
    assert len(report["selected_digest"]) == 64


def test_load_beir_zip_refuses_md5_mismatch_and_bad_grade(tmp_path):
    docs = [{"_id": "d1", "title": "", "text": "alpha beta"}]
    queries = [{"_id": "q1", "text": "alpha"}]
    path, spec = _zip(tmp_path, docs, queries, [("q1", "d1", 1)])
    with pytest.raises(ValueError, match="MD5"):
        load_beir_zip(path, spec={**spec, "published_md5": "0" * 32})
    path2, spec2 = _zip(tmp_path, docs, queries, [("q1", "d1", 7)],
                        dataset="toy2")
    with pytest.raises(ValueError, match="grade outside"):
        load_beir_zip(path2, spec=spec2)


def test_relaxed_report_binary_mrr_and_self_exclusion(tmp_path):
    docs = [{"_id": "q1", "title": "", "text": "vacina saude argumento"},
            {"_id": "d1", "title": "", "text": "vacina saude publica"},
            {"_id": "d2", "title": "", "text": "painel solar"}]
    queries = [{"_id": "q1", "text": "vacina saude"},
               {"_id": "q2", "text": "vacina painel"}]
    qrels = [("q1", "d1", 1), ("q2", "d2", 1)]
    path, spec = _zip(tmp_path, docs, queries, qrels)
    index, measured, _report = load_beir_zip(path, spec=spec)
    report = relaxed_report(index, measured, exclude_self=True)
    assert report["relevance_threshold"] == 1
    assert report["exclude_self"] is True
    for arm in ("relaxed", "active", "bm25_and", "current_and"):
        # Binary qrels: grade-2 fields are null, never a fake zero.
        assert report[arm]["mrr_grade2"] is None
        assert report[arm]["top1_grade2"] is None
        assert 0.0 <= report[arm]["mrr"] <= 1.0
    # q1 retrieves d1 (not itself); q2 is AND-empty, relaxed rescues.
    assert report["current_and"]["zero_queries"] == 1
    assert report["active"]["zero_queries"] == 0
    assert report["active"]["ndcg10"] > report["current_and"]["ndcg10"]
    assert report["causes"] == {"empty_no_cooccurrence": 1,
                                 "nonempty": 1}
