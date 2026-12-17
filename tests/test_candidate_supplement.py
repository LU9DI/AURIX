"""Opt-in thin-AND supplement + audit: mechanism + frozen gate.

Gate frozen before first execution
(docs/CANDIDATE_SUPPLEMENT.md): thin Recall@10 delta >= +0.50
vs relaxed baseline on the NEW synthetic fixture, paired sign
test p < 0.01, full/empty control arms identical, audit flags
40/40 thin, p95 < 80 ms.  Defaults byte-identical.
"""

import pytest

from aurix.candidate_supplement import (
    candidate_audit, search_supplemented)
from aurix.content_index import ContentIndex
from aurix.evaluation.candidate_supplement import evaluate


def _index():
    idx = ContentIndex()
    idx.register("s", "and-hit", title="unico",
                 body="vacina campanha saude contexto geral")
    idx.register("s", "target", title="alvo",
                 body="vacina campanha vacina campanha registro")
    for j in range(12):
        idx.register("s", f"one-{j}", title=f"solo{j}",
                     body=" ".join(["vacina"] * 8))
    return idx


def test_thin_and_supplemented_quorum_excludes_one_term():
    idx = _index()
    base = idx.search("vacina campanha saude", limit=10)
    assert [h["id"] for h in base] == ["and-hit"]
    hits = search_supplemented(idx, "vacina campanha saude")
    assert [h["id"] for h in hits] == ["and-hit", "target"]
    assert hits[0]["candidate_origin"] == "and"
    assert hits[1]["candidate_origin"] == "supplement"
    assert hits[1]["matched_terms"] == 2
    assert hits[1]["query_term_count"] == 3


def test_full_and_empty_and_keep_baseline_identical():
    idx = ContentIndex()
    for j in range(12):
        idx.register("s", f"full-{j}", title=f"f{j}",
                     body="alfa beta gama contexto")
    idx.register("s", "ab", title="ab", body="delta epsilon nota")
    idx.register("s", "bc", title="bc", body="epsilon zeta nota")
    for query in ("alfa beta gama", "delta epsilon zeta"):
        base = idx.search(query, limit=10)
        hits = search_supplemented(idx, query, limit=10)
        assert [h["id"] for h in hits] == [h["id"] for h in base]
        assert all(h["candidate_origin"] != "supplement"
                   for h in hits)


def test_audit_names_thin_empty_and_full():
    idx = _index()
    audit = candidate_audit(idx, "vacina campanha saude")
    assert audit["and_count"] == 1
    assert audit["thin_and"] is True
    assert audit["empty_and"] is False
    assert audit["quorum"] == 2
    assert audit["matched_histogram"] == {"1": 12, "2": 1}
    assert audit["supplement_eligible"] == 1
    empty = candidate_audit(idx, "vacina campanha inexistente")
    assert empty["empty_and"] is True
    assert empty["oov_terms"] == ["inexistente"]


def test_default_unchanged_and_oov_empty():
    idx = _index()
    before = idx.search("vacina campanha saude")
    search_supplemented(idx, "vacina campanha saude")
    assert idx.search("vacina campanha saude") == before
    assert search_supplemented(idx, "zxqwvbnm") == []
    single = search_supplemented(idx, "vacina", limit=5)
    assert [h["id"] for h in single] == [
        h["id"] for h in idx.search("vacina", limit=5)]


def test_invalid_bounds_refused():
    idx = _index()
    with pytest.raises(ValueError):
        search_supplemented(idx, "vacina campanha", limit=0)
    with pytest.raises(ValueError):
        search_supplemented(idx, "vacina campanha", pool=5)
    with pytest.raises(ValueError):
        search_supplemented(idx, "vacina campanha saude",
                            min_matched=3)
    with pytest.raises(ValueError):
        candidate_audit(idx, "vacina", min_candidates=0)


def test_pre_registered_gate():
    result = evaluate()
    assert result["delta"] >= 0.50
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["full_identical"] == result["n_full"]
    assert result["empty_identical"] == result["n_empty"]
    assert result["thin_flagged_by_audit"] == result["n_thin"]
    assert result["supplemented_p95_ms"] < 80
