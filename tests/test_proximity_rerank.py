"""Opt-in proximity rerank: mechanism + frozen gate.

Gate frozen before first execution (docs/PROXIMITY_RERANK.md):
target Recall@10 delta >= +0.40 vs relaxed baseline on the NEW
synthetic fixture, paired sign test p < 0.01, window=2 identical
40/40, scattered controls identical 20/20, p95 < 80 ms.
Defaults byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.proximity_rerank import evaluate
from aurix.proximity_rerank import proximity_audit, search_proximity


def _index():
    idx = ContentIndex()
    filler = " ".join(f"longe{k}" for k in range(15))
    for j in range(12):
        idx.register(
            "s", f"scattered-{j}", title=f"espalhado{j}",
            body=f"vacina {filler} campanha {filler} posto "
                 f"{filler} vacina {filler} campanha {filler} posto")
    for j in range(5):
        idx.register(
            "s", f"close-{j}", title=f"perto{j}",
            body=f"posto meio{j} vacina junto{j} campanha detalhe{j}")
    return idx


def test_close_non_phrase_beats_scattered():
    idx = _index()
    base = idx.search("vacina campanha posto", limit=10)
    assert all(h["id"].startswith("scattered-") for h in base)
    hits = search_proximity(idx, "vacina campanha posto", limit=10,
                            pool=50, window=8)
    assert sum(h["id"].startswith("close-") for h in hits) == 5
    assert all(h["proximity_match"] and h["proximity_span"] == 5
               for h in hits[:5])
    assert all("baseline_rank" in h and "proximity_field" in h
               for h in hits)
    # Default search untouched by the opt-in call.
    assert idx.search("vacina campanha posto", limit=10) == base


def test_no_match_and_single_term_keep_baseline():
    idx = _index()
    base = idx.search("vacina campanha posto", limit=10)
    narrow = search_proximity(idx, "vacina campanha posto",
                              limit=10, pool=50, window=2)
    assert [h["id"] for h in narrow] == [h["id"] for h in base]
    single = search_proximity(idx, "vacina", limit=10)
    assert [h["id"] for h in single] == [
        h["id"] for h in idx.search("vacina", limit=10)]
    assert search_proximity(idx, "termoausente", limit=10) == []
    audit = proximity_audit(idx, "vacina campanha posto", limit=10,
                            pool=50, window=8)
    assert audit["baseline_topk_matches"] == 0
    assert audit["proximity_topk_matches"] == 5
    assert audit["order_changed"] is True


def test_validation():
    idx = _index()
    for kwargs in ({"limit": 0}, {"pool": 101}, {"window": 1},
                   {"window": 51}, {"ranking": "nope"}):
        with pytest.raises(ValueError):
            search_proximity(idx, "vacina", **kwargs)
    with pytest.raises(ValueError):
        search_proximity(idx, 42)


def test_preregistered_synthetic_gate():
    result = evaluate()
    assert result["delta"] >= 0.40
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["window2_identical"] == result["n_queries"]
    assert result["control_identical"] == result["n_controls"]
    assert result["proximity_p95_ms"] < 80
