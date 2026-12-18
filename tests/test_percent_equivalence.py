"""Percent equivalence: opt-in rescue, guards, gate."""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.percent_equivalence import evaluate
from aurix.percent_equivalence import (
    equivalent_forms,
    search_percent_equivalence,
    transformed_queries,
    word_form,
)


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "sym", title="50% desconto",
                   body="desconto registro")
    index.register("s", "word", title="cinquenta por cento juros",
                   body="juros registro")
    index.register("s", "plain", title="50 itens desconto",
                   body="desconto estoque")
    return index


def test_word_form_compounds_and_bounds():
    assert word_form(0) == "zero"
    assert word_form(1) == "um"
    assert word_form(25) == "vinte e cinco"
    assert word_form(100) == "cem"
    assert word_form(101) is None
    assert word_form(True) is None


def test_equivalent_forms_same_value():
    assert set(equivalent_forms(50)) == {
        "50", "50 por cento", "50 porcento",
        "cinquenta por cento"}
    assert "150 por cento" in equivalent_forms(150)
    assert equivalent_forms(1000) == ()
    assert equivalent_forms(-1) == ()


def test_transformed_queries_both_directions():
    assert "50 desconto" in transformed_queries(
        "cinquenta por cento desconto")
    assert "50 desconto" in transformed_queries(
        "50 por cento desconto")
    assert "cinquenta por cento juros" in transformed_queries(
        "50% juros")
    assert "25 taxa" in transformed_queries(
        "vinte e cinco por cento taxa")
    assert "1 taxa" in transformed_queries("um por cento taxa")
    assert "50 desconto" not in transformed_queries(
        "50% desconto")  # original token form excluded


def test_guards_refuse():
    for query in ("2,5% desconto", "2,5 por cento desconto",
                  "050% desconto", "050 por cento desconto",
                  "por cento desconto", "metade desconto",
                  "desconto comum"):
        assert transformed_queries(query) == (), query


def test_rescue_and_untouched_working_query():
    index = _index()
    hits = search_percent_equivalence(
        index, "cinquenta por cento desconto", limit=10)
    # Additive rescue: baseline keeps leading slots (B,B,R).
    assert hits[0]["percent_equivalence"] is False
    assert any(h["id"] == "sym" and h["percent_equivalence"]
               for h in hits)
    hits = search_percent_equivalence(index, "50% juros",
                                      limit=10)
    # Tiny index: target already in relaxed baseline, so it
    # is not re-added as fresh rescue (fixture-scale rescue
    # is covered by the pre-registered gate test).
    assert any(h["id"] == "word" for h in hits)
    # Working AND query: byte-identical modulo annotations.
    base = index.search("50% desconto", limit=10)
    hits = search_percent_equivalence(index, "50% desconto",
                                      limit=10)
    assert [{k: v for k, v in h.items()
             if k not in ("percent_equivalence",
                          "transformed_query")}
            for h in hits] == base
    assert all(h["percent_equivalence"] is False for h in hits)


def test_validation():
    index = _index()
    with pytest.raises(ValueError):
        search_percent_equivalence(index, "50% desconto",
                                   limit=0)
    with pytest.raises(ValueError):
        search_percent_equivalence(index, "50% desconto",
                                   ranking="nope")
    with pytest.raises(ValueError):
        search_percent_equivalence(index, 50)  # type: ignore[arg-type]


def test_pre_registered_gate():
    out = evaluate()
    assert out["gate_pass"] is True, out
