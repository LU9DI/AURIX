"""Opt-in BRL currency equivalence; default untouched."""

from aurix.content_index import ContentIndex
from aurix.currency_equivalence import (
    equivalent_forms, search_currency_equivalence,
    transformed_queries)
from aurix.evaluation.currency_equivalence import evaluate


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="1500 reais multa",
                   body="multa registro")
    index.register("s", "b", title="R$ 2.500,00 taxa",
                   body="taxa registro")
    for i in range(30):
        index.register("s", f"r{i}", title="multa multa multa",
                       body="multa contexto")
    return index


def test_equivalent_forms_exact_amount():
    forms = equivalent_forms(150000)
    assert "1500 reais" in forms and "r 1 500 00" in forms
    assert "1 5 mil reais" in forms
    assert equivalent_forms(0) == ()
    assert equivalent_forms(-100) == ()
    assert "50 centavos" in equivalent_forms(50)
    assert "1 real" in equivalent_forms(100)


def test_transformed_both_directions():
    assert "1500 reais multa" in transformed_queries(
        "R$ 1.500,00 multa")
    assert "r 2 500 00 taxa" in transformed_queries(
        "2500 reais taxa")
    assert "r 1 500 00 multa" in transformed_queries(
        "1,5 mil reais multa")


def test_guards_refuse():
    for q in ("US$ 100 multa", "$ 100 multa",
              "100 dolares multa", "-50 reais multa",
              "50% multa", "1,500 reais multa",
              "R$ 1.50,00 multa", "01.500,00 reais multa",
              "tempo real multa", "R$ 0,00 multa",
              "1,5 reais multa", "1500 multa"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_currency_equivalence(
        _index(), "R$ 1.500,00 multa", limit=10)
    rescued = [h for h in hits if h["currency_equivalence"]]
    assert [h["id"] for h in rescued] == ["a"]
    assert rescued[0]["transformed_query"] == "1500 reais multa"
    assert len(hits) <= 10


def test_working_and_query_untouched():
    index = _index()
    base = index.search("1500 reais multa", limit=10)
    hits = search_currency_equivalence(
        index, "1500 reais multa", limit=10)
    assert all(not h["currency_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_currency_equivalence(index, "multa", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
