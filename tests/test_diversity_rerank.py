"""Opt-in MMR diversity rerank: mechanism + frozen gate.

Gate frozen before first execution (docs/DIVERSITY_RERANK.md):
distinct-target Recall@10 delta >= +0.40 vs relaxed baseline on
the NEW synthetic fixture, paired sign test p < 0.01, top-1
preserved 40/40, lambda=1 identical 40/40, p95 < 80 ms.
Defaults byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.diversity_rerank import diversity_audit, search_diverse
from aurix.evaluation.diversity_rerank import evaluate


def _index():
    idx = ContentIndex()
    shared = " ".join(f"comum{j}" for j in range(20))
    for j in range(12):
        idx.register("s", f"dup-{j}", title=f"copia{j}",
                     body=f"vacina campanha vacina campanha "
                          f"vacina campanha {shared} variante{j}")
    for j in range(5):
        distinct = " ".join(f"distinto{j}x{k}" for k in range(15))
        idx.register("s", f"distinct-{j}", title=f"unico{j}",
                     body=f"vacina campanha {distinct}")
    return idx


def test_mmr_frees_slots_from_near_duplicates():
    idx = _index()
    base = idx.search("vacina campanha", limit=10)
    assert all(h["id"].startswith("dup-") for h in base)
    hits = search_diverse(idx, "vacina campanha", limit=10,
                          pool=50, lambda_=0.5)
    assert hits[0]["id"] == base[0]["id"]
    assert sum(h["id"].startswith("distinct-") for h in hits) >= 3
    assert all("baseline_rank" in h and "mmr_score" in h
               and "max_similarity_to_selected" in h for h in hits)


def test_lambda_one_and_empty_keep_baseline():
    idx = _index()
    base = idx.search("vacina campanha", limit=10)
    hits = search_diverse(idx, "vacina campanha", limit=10,
                          pool=50, lambda_=1.0)
    assert [h["id"] for h in hits] == [h["id"] for h in base]
    assert search_diverse(idx, "termoausente", limit=10) == []
    audit = diversity_audit(idx, "vacina campanha", limit=10,
                            pool=50, lambda_=0.5)
    assert audit["top1_preserved"] is True
    assert (audit["diverse_mean_pairwise_similarity"]
            < audit["baseline_mean_pairwise_similarity"])


def test_validation():
    idx = _index()
    for kwargs in ({"limit": 0}, {"pool": 101}, {"lambda_": 1.5},
                   {"ranking": "nope"}):
        with pytest.raises(ValueError):
            search_diverse(idx, "vacina", **kwargs)
    with pytest.raises(ValueError):
        search_diverse(idx, 42)


def test_preregistered_synthetic_gate():
    result = evaluate()
    assert result["delta"] >= 0.40
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["top1_preserved"] == result["n_queries"]
    assert result["lambda1_identical"] == result["n_queries"]
    assert result["diverse_p95_ms"] < 80
