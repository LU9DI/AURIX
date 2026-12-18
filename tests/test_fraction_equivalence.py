"""Opt-in PT-BR fraction-equivalence rescue (shadow only)."""

from fractions import Fraction

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.fraction_equivalence import evaluate
from aurix.fraction_equivalence import (
    equivalent_forms,
    search_fraction_equivalence,
    transformed_queries,
)


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "half", title="1/2 desconto",
                   body="desconto registro")
    index.register("s", "word", title="três quartos juros",
                   body="juros registro")
    for i in range(30):
        index.register("s", f"rep-{i}", title="desconto desconto",
                       body="desconto contexto")
        index.register("s", f"repj-{i}", title="juros juros",
                       body="juros contexto")
    return index


def test_equivalent_forms_same_value_only():
    forms = equivalent_forms(Fraction(1, 2))
    assert "metade" in forms and "1 2" in forms
    assert "2 4" in forms and "0 5" in forms
    assert "dois quartos" in forms
    assert equivalent_forms(Fraction(3, 2)) == ()
    assert equivalent_forms(Fraction(1, 11)) == ()
    assert "0 33" not in equivalent_forms(Fraction(1, 3))


def test_transformed_queries_both_directions():
    assert "1 2 desconto" in transformed_queries(
        "metade desconto")
    assert "metade juros" in transformed_queries("1/2 juros")
    assert "tres quartos taxa" in transformed_queries(
        "0,75 taxa")
    assert "3 4 juros" in transformed_queries(
        "três quartos juros")
    assert "3 4 juros" in transformed_queries("3 quartos juros")


def test_guards_refuse():
    for query in ("3/2 desconto", "0/2 desconto", "1/0 desconto",
                  "1/11 desconto", "01/2 desconto",
                  "50% desconto", "0,33 desconto", "2,5 desconto",
                  "meio desconto", "um meio desconto",
                  "quarto desconto", "desconto"):
        assert transformed_queries(query) == (), query


def test_word_query_rescues_symbol_doc():
    hits = search_fraction_equivalence(_index(), "metade desconto")
    rescued = [h for h in hits if h["fraction_equivalence"]]
    assert rescued and rescued[0]["id"] == "half"
    assert len(hits) <= 10


def test_symbol_query_rescues_word_doc():
    hits = search_fraction_equivalence(_index(), "3/4 juros")
    rescued = [h for h in hits if h["fraction_equivalence"]]
    assert rescued and rescued[0]["id"] == "word"


def test_working_query_untouched_and_validation():
    index = _index()
    base = index.search("1/2 desconto", limit=10)
    hits = search_fraction_equivalence(index, "1/2 desconto")
    assert [{k: v for k, v in h.items()
             if k not in ("fraction_equivalence",
                          "transformed_query")}
            for h in hits] == base
    assert all(h["fraction_equivalence"] is False for h in hits)
    with pytest.raises(ValueError):
        search_fraction_equivalence(index, "metade", limit=0)
    with pytest.raises(ValueError):
        search_fraction_equivalence(index, "metade",
                                    ranking="nope")


def test_pre_registered_gate_passes():
    result = evaluate()
    assert result["gate_pass"] is True, result
