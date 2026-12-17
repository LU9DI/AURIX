"""Opt-in phrase rerank: mechanism + pre-registered gate.

Gate frozen before first execution (docs/PHRASE_RERANK.md):
phrase Recall@10 delta >= +0.50 vs relaxed baseline on the NEW
synthetic fixture, paired sign test p < 0.01, control and
no-phrase arms identical, p95 < 80 ms.  Defaults byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.phrase import evaluate
from aurix.phrase_search import search_phrase_reranked


def _index():
    idx = ContentIndex()
    idx.register("s", "phrase", title="resumo",
                 body="vacina campanha saude publica")
    for j in range(12):
        idx.register("s", f"scattered-{j}", title=f"nota{j}",
                     body="vacina contexto geral campanha "
                          "vacina contexto geral campanha")
    return idx


def test_phrase_hit_rescued_from_below_top10():
    idx = _index()
    assert "phrase" not in {h["id"]
                            for h in idx.search("vacina campanha", limit=10)}
    hits = search_phrase_reranked(idx, "vacina campanha")
    assert hits[0]["id"] == "phrase"
    assert hits[0]["phrase_match"] is True
    assert hits[0]["phrase_count_body"] == 1
    assert hits[0]["baseline_rank"] >= 10


def test_single_term_and_no_phrase_keep_baseline_order():
    idx = _index()
    for query in ("vacina", "campanha saude"):
        base = idx.search(query, limit=10)
        hits = search_phrase_reranked(idx, query, limit=10)
        assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_accent_folded_phrase_and_default_unchanged():
    idx = ContentIndex()
    idx.register("s", "a", title="Navegação Espacial",
                 body="orbita baixa")
    idx.register("s", "b", title="espacial",
                 body="navegacao contexto espacial navegacao")
    before = idx.search("navegacao espacial")
    hits = search_phrase_reranked(idx, "navegacao espacial")
    assert hits[0]["id"] == "a"
    assert hits[0]["phrase_count_title"] == 1
    assert idx.search("navegacao espacial") == before
    assert search_phrase_reranked(idx, "zxqwvbnm") == []


def test_invalid_bounds_refused():
    idx = _index()
    with pytest.raises(ValueError):
        search_phrase_reranked(idx, "vacina campanha", pool=5)
    with pytest.raises(ValueError):
        search_phrase_reranked(idx, "vacina campanha", limit=0)


def test_pre_registered_gate():
    result = evaluate()
    assert result["delta"] >= 0.50
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["control_identical"] == result["n_control"]
    assert result["no_phrase_identical"] == result["n_no_phrase"]
    assert result["phrase_p95_ms"] < 80
