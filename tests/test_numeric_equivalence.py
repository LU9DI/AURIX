"""Opt-in PT-BR numeric equivalence: mechanism + frozen gate.

Gate frozen before first execution
(docs/NUMERIC_EQUIVALENCE.md): grouped/scale/word Recall@10
delta >= +0.50 vs relaxed baseline, paired sign test
p < 0.01 per arm, no baseline-only case, correct/nonsense/
guard identical, p95 < 80 ms.  Defaults byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.numeric_equivalence import evaluate
from aurix.numeric_equivalence import (
    equivalent_forms,
    search_numeric_equivalence,
    transformed_queries,
)


def _index():
    idx = ContentIndex()
    idx.register("s", "a", title="1.000 reais",
                 body="reais registro")
    idx.register("s", "b", title="2 mil creditos",
                 body="creditos registro")
    idx.register("s", "c", title="duas parcelas",
                 body="parcelas registro")
    for ctx in ("reais", "creditos", "parcelas"):
        for i in range(12):
            idx.register("s", f"r-{ctx}-{i}",
                         title=f"{ctx} {ctx} {ctx}",
                         body=f"{ctx} contexto geral")
    return idx


def test_equivalent_forms_are_same_value_only():
    assert set(equivalent_forms(1000)) == {
        "1000", "1 000", "1 mil"}
    assert set(equivalent_forms(2000000)) == {
        "2000000", "2 000 000", "2 milhoes"}
    assert set(equivalent_forms(2)) == {"2", "dois", "duas"}
    assert equivalent_forms(-1) == ()
    assert equivalent_forms(True) == ()


def test_transformed_queries_and_guards():
    assert "1 000 reais" in transformed_queries("1000 reais")
    assert "1000 reais" in transformed_queries("1.000 reais")
    assert "2000 reais" in transformed_queries("dois mil reais")
    # Codes, articles and decimals are never values.
    assert transformed_queries("007 registro") == ()
    assert transformed_queries("uma parcela") == ()
    assert transformed_queries("1,5 mil reais") == ()
    assert transformed_queries("versao 1.5 registro") == ()


def test_grouped_document_rescued_additively():
    idx = _index()
    base = idx.search("1000 reais", limit=10)
    assert "a" not in {h["id"] for h in base}
    hits = search_numeric_equivalence(idx, "1000 reais", limit=10)
    rescued = [h for h in hits if h["numeric_equivalence"]]
    assert [h["id"] for h in rescued] == ["a"]
    assert rescued[0]["transformed_query"] == "1 000 reais"
    kept = [h["id"] for h in hits if not h["numeric_equivalence"]]
    assert kept == [h["id"] for h in base][:len(kept)]
    assert len(kept) >= 7  # baseline keeps majority slots


def test_scale_and_word_forms_rescued():
    idx = _index()
    hits = search_numeric_equivalence(idx, "2000 creditos")
    assert "b" in {h["id"] for h in hits
                   if h["numeric_equivalence"]}
    hits = search_numeric_equivalence(idx, "2 parcelas")
    assert "c" in {h["id"] for h in hits
                   if h["numeric_equivalence"]}


def test_working_query_and_guards_untouched():
    idx = _index()
    for query in ("1.000 reais", "007 reais", "uma reais",
                  "zxqw reais"):
        base = idx.search(query, limit=10)
        hits = search_numeric_equivalence(idx, query, limit=10)
        stripped = [{k: v for k, v in h.items()
                     if k not in ("numeric_equivalence",
                                  "transformed_query")}
                    for h in hits]
        assert stripped == base
        assert all(h["numeric_equivalence"] is False
                   for h in hits)


def test_validation():
    idx = _index()
    with pytest.raises(ValueError):
        search_numeric_equivalence(idx, 123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        search_numeric_equivalence(idx, "1000 reais", limit=0)
    with pytest.raises(ValueError):
        search_numeric_equivalence(idx, "1000 reais",
                                   ranking="tfidf")


def test_pre_registered_synthetic_gate():
    out = evaluate()
    for arm in ("grouped", "scale", "word"):
        assert out[f"{arm}_delta"] >= 0.50, out
        assert out[f"{arm}_sign_test_p_one_sided"] < 0.01, out
        assert out[f"{arm}_only_baseline"] == 0, out
    assert out["correct_identical"] == out["n_correct"] == 20
    assert out["nonsense_identical"] == out["n_nonsense"] == 20
    assert out["guard_identical"] == out["n_guard"] == 10
    assert out["rescue_p95_ms"] < 80, out
