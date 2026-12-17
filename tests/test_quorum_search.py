"""Opt-in quorum fallback: mechanism + frozen gate.

Gate frozen before first execution (docs/QUORUM_FALLBACK.md):
target Recall@10 delta >= +0.40 vs relaxed baseline on the NEW
synthetic fixture, paired sign test p < 0.01, plain and
empty-quorum controls identical 20/20, p95 < 80 ms.  Defaults
byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.quorum_search import evaluate
from aurix.quorum_search import quorum_audit, search_quorum


def _index():
    idx = ContentIndex()
    for i in range(50):
        idx.register("s", f"filler-{i}", title=f"geral{i}",
                     body=f"contexto geral registro item{i}")
    for j in range(12):
        idx.register("s", f"repeater-{j}", title=f"repete{j}",
                     body=" ".join(["vacina"] * 20 + [f"ruido{j}"]))
    for j in range(5):
        idx.register("s", f"target-{j}", title=f"alvo{j}",
                     body=f"vacina campanha detalhe{j}")
    idx.register("s", "singleton", title="solo",
                 body="posto isolado")
    return idx


def test_empty_and_quorum_beats_or_repeaters():
    idx = _index()
    query = "vacina campanha posto ausente"
    base = idx.search(query, limit=10)
    assert all(h["id"].startswith("repeater-") for h in base)
    hits = search_quorum(idx, query, limit=10)
    assert [h["id"] for h in hits] == [f"target-{j}"
                                       for j in range(5)]
    assert all(h["quorum_applied"] for h in hits)
    assert hits[0]["quorum"] == 2
    assert hits[0]["matched_terms"] == 2
    # Default search untouched by the opt-in call.
    assert idx.search(query, limit=10) == base


def test_no_quorum_cases_keep_baseline():
    idx = _index()
    for query in ("vacina campanha",        # AND non-empty
                  "vacina posto",           # <3 present terms
                  "vacina ausente1 ausente2"):  # 1 present term
        hits = search_quorum(idx, query, limit=10)
        assert [h["id"] for h in hits] == [
            h["id"] for h in idx.search(query, limit=10)]
        assert all(not h["quorum_applied"] for h in hits)
    audit = quorum_audit(idx, "vacina campanha posto ausente")
    assert audit["quorum_applied"] is True
    assert audit["quorum"] == 2
    assert audit["quorum_candidate_count"] == 5
    assert audit["and_nonempty"] is False


def test_validation():
    idx = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "nope"}, {"min_matched": 1}):
        with pytest.raises(ValueError):
            search_quorum(idx, "vacina", **kwargs)
    with pytest.raises(ValueError):
        search_quorum(idx, 42)
    with pytest.raises(ValueError):
        search_quorum(idx, "vacina campanha posto ausente",
                      min_matched=3)


def test_preregistered_synthetic_gate():
    result = evaluate()
    assert result["delta"] >= 0.40
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["plain_identical"] == result["n_controls"]
    assert result["empty_quorum_identical"] == result["n_controls"]
    assert result["quorum_p95_ms"] < 80
