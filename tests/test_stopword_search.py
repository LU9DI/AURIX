"""Opt-in stopword rescue: mechanism + frozen gate.

Gate frozen before first execution (docs/STOPWORD_RESCUE.md):
target Recall@10 delta >= +0.40 vs relaxed baseline on the NEW
synthetic fixture, paired sign test p < 0.01, plain and no-rescue
controls identical 20/20, p95 < 80 ms.  Defaults byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.stopword_search import evaluate
from aurix.stopword_search import search_stopwords, stopword_audit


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
                     body=f"vacina campanha posto detalhe{j}")
    return idx


def test_natural_query_rescued_to_and():
    idx = _index()
    query = "o que e vacina para campanha em posto"
    base = idx.search(query, limit=10)
    assert all(h["id"].startswith("repeater-") for h in base)
    hits = search_stopwords(idx, query, limit=10)
    assert [h["id"] for h in hits] == [f"target-{j}"
                                       for j in range(5)]
    assert all(h["stopword_rescue"] for h in hits)
    assert hits[0]["removed_stopwords"] == ["o", "que", "e",
                                            "para", "em"]
    assert hits[0]["effective_query"] == "vacina campanha posto"
    # Default search untouched by the opt-in call.
    assert idx.search(query, limit=10) == base


def test_no_rescue_cases_keep_baseline():
    idx = _index()
    for query in ("vacina campanha posto",          # no stopwords
                  "o que e para em ausente",        # stripped AND empty
                  "o que e para em",                # only stopwords
                  "vacina sem campanha"):           # negation kept
        hits = search_stopwords(idx, query, limit=10)
        assert [h["id"] for h in hits] == [
            h["id"] for h in idx.search(query, limit=10)]
        assert all(not h["stopword_rescue"] for h in hits)
    audit = stopword_audit(
        idx, "o que e vacina para campanha em posto", limit=10)
    assert audit["rescue_applied"] is True
    assert audit["kept_terms"] == ["vacina", "campanha", "posto"]
    assert audit["order_changed"] is True


def test_validation():
    idx = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "nope"}):
        with pytest.raises(ValueError):
            search_stopwords(idx, "vacina", **kwargs)
    with pytest.raises(ValueError):
        search_stopwords(idx, 42)


def test_preregistered_synthetic_gate():
    result = evaluate()
    assert result["delta"] >= 0.40
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0
    assert result["plain_identical"] == result["n_controls"]
    assert result["no_rescue_identical"] == result["n_controls"]
    assert result["rescue_p95_ms"] < 80
