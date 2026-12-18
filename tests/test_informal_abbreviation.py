"""Opt-in PT-BR informal abbreviation: mechanism + frozen gate.

Gate frozen before first execution
(docs/INFORMAL_ABBREVIATION.md): abbrev/reverse/multiword
Recall@10 delta >= +0.50 vs relaxed baseline, paired sign test
p < 0.01 per arm, no baseline-only case,
correct/nonsense/guard identical, p95 < 80 ms.  Defaults
byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.informal_abbreviation import evaluate
from aurix.informal_abbreviation import (
    equivalent_forms,
    search_informal_abbreviation,
    transformed_queries,
)


def _index():
    idx = ContentIndex()
    idx.register("s", "a", title="voce tambem hoje",
                 body="reuniao registro")
    idx.register("s", "b", title="msg pfv",
                 body="aviso registro")
    for ctx in ("reuniao", "aviso"):
        for i in range(12):
            idx.register("s", f"r-{ctx}-{i}",
                         title=f"{ctx} {ctx} {ctx}",
                         body=f"{ctx} contexto geral")
    return idx


def test_equivalent_forms_table_only():
    assert set(equivalent_forms("vc")) == {"vc", "voce"}
    assert set(equivalent_forms("você")) == {"vc", "voce"}
    assert set(equivalent_forms("pfv")) == {"pfv", "por favor"}
    assert set(equivalent_forms("qualquer")) == {
        "qualquer", "qqr", "qlqr"}
    for bad in ("pq", "mt", "obg", "num", "q", "n", "casa", ""):
        assert equivalent_forms(bad) == ()
    assert equivalent_forms(None) == ()


def test_transformed_queries_and_guards():
    assert "voce reuniao" in transformed_queries("vc reuniao")
    assert "vc reuniao" in transformed_queries("voce reuniao")
    assert "por favor aviso" in transformed_queries("pfv aviso")
    assert "pfv aviso" in transformed_queries("por favor aviso")
    assert "de novo aviso" in transformed_queries("dnv aviso")
    # Ambiguous forms never transform.
    for bad in ("pq", "mt", "obg", "num", "q", "td", "abs"):
        assert transformed_queries(f"{bad} reuniao") == ()
    assert transformed_queries("reuniao registro") == ()


def test_rescue_both_directions_and_annotation():
    idx = _index()
    hits = search_informal_abbreviation(idx, "vc reuniao", limit=10)
    rescued = [h for h in hits if h["informal_abbreviation"]]
    assert [h["id"] for h in rescued] == ["a"]
    assert rescued[0]["transformed_query"] == "voce reuniao"
    hits = search_informal_abbreviation(
        idx, "mensagem aviso", limit=10)
    rescued = [h for h in hits if h["informal_abbreviation"]]
    assert [h["id"] for h in rescued] == ["b"]


def test_working_query_and_defaults_untouched():
    idx = _index()
    base = idx.search("voce reuniao", limit=10)
    hits = search_informal_abbreviation(idx, "voce reuniao",
                                        limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("informal_abbreviation",
                              "transformed_query")}
                for h in hits]
    assert stripped == base
    assert all(h["informal_abbreviation"] is False for h in hits)
    # Default search itself carries no annotation keys.
    assert all("informal_abbreviation" not in h for h in base)


def test_validation():
    idx = _index()
    with pytest.raises(ValueError):
        search_informal_abbreviation(idx, "vc", limit=0)
    with pytest.raises(ValueError):
        search_informal_abbreviation(idx, "vc", ranking="x")
    with pytest.raises(ValueError):
        search_informal_abbreviation(idx, None)
    assert search_informal_abbreviation(idx, "   ") == []


def test_frozen_synthetic_gate():
    out = evaluate()
    for arm in ("abbrev", "reverse", "multiword"):
        assert out[f"{arm}_delta"] >= 0.50, out
        assert out[f"{arm}_sign_test_p_one_sided"] < 0.01, out
        assert out[f"{arm}_only_baseline"] == 0, out
    for arm in ("correct", "nonsense", "guard"):
        assert out[f"{arm}_identical"] == out[f"n_{arm}"], out
    assert out["rescue_p95_ms"] < 80, out
