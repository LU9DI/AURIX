"""Opt-in PT-BR blood-pressure equivalence (shadow only)."""

import pytest

from aurix.blood_pressure_equivalence import (
    equivalent_forms, search_blood_pressure_equivalence,
    transformed_queries)
from aurix.content_index import ContentIndex
from aurix.evaluation.blood_pressure_equivalence import evaluate


def test_colloquial_and_full_are_the_same_reading():
    forms = equivalent_forms("12 por 8")
    assert "120 80" in forms and "120 80 mmhg" in forms
    assert "doze por oito" in forms
    assert equivalent_forms("120/80") == forms
    assert equivalent_forms("120x80 mmhg".replace(" mmhg", "")) == forms
    assert equivalent_forms("doze por oito") == forms
    assert equivalent_forms("12x8") == forms


def test_non_multiple_of_ten_gets_no_colloquial_form():
    forms = equivalent_forms("121/79")
    assert forms == ("121 79", "121 por 79", "121 79 mmhg")


def test_context_is_required_for_queries():
    assert transformed_queries("12 por 8 exame") == ()
    assert transformed_queries("doze por oito") == ()
    out = transformed_queries("pressao 12 por 8 exame")
    assert "pressao 120 80 exame" in out
    assert "pressao doze por oito exame" in out
    assert "pressao 12 por 8 exame" not in out
    # Accented context folds.
    assert transformed_queries("pressão 12 por 8") != ()
    assert transformed_queries("hipertensao 14 por 9") != ()


def test_full_query_rewrites_to_colloquial():
    out = transformed_queries("pressao 140/90 consulta")
    assert "pressao 14 por 9 consulta" in out
    assert "pressao quatorze por nove consulta" in out


@pytest.mark.parametrize("query", [
    "pressao 8 por 12 exame",        # inverted
    "pressao 120 por 8 exame",       # mixed scale
    "pressao 35 por 20 exame",       # in-between scale
    "pressao doze por 80 exame",     # word + full scale
    "pressao 12 por 8 por 6 exame",  # chained
    "pressao 120/80/60 exame",       # chained
    "pressao 12,5 por 8 exame",      # decimal half reading
    "pressao 012 por 08 exame",      # leading-zero code
    "pressao 0 por 0 exame",
    "pressao -12 por 8 exame",
    "pressao 27 por 9 exame",        # 270 systolic: out of range
    "pressao 12 por 8 e 14 por 9 exame",  # two readings
    "pressao arterial normal exame",      # no reading
])
def test_guards_refuse(query):
    assert transformed_queries(query) == ()


def test_equivalent_forms_refuses_garbage():
    for bad in ("", "pressao", "12", "12 por", "abc por def",
                "8 por 12", None, 12080):
        assert equivalent_forms(bad) == ()


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("syn", "target", title="120/80 mmhg pressao",
                   body="pressao exame registro")
    for i in range(15):
        index.register("syn", f"rep-{i}",
                       title="exame exame exame",
                       body="exame pressao arterial por mmhg")
    return index


def test_rescue_is_additive_capped_and_annotated():
    index = _index()
    hits = search_blood_pressure_equivalence(
        index, "pressao 12 por 8 exame", limit=10)
    rescued = [h for h in hits if h["blood_pressure_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"].startswith("pressao ")
    assert len(hits) == 10
    assert all(h["transformed_query"] is None
               for h in hits if not h["blood_pressure_equivalence"])


def test_working_and_query_is_untouched():
    index = _index()
    base = index.search("pressao 120/80 exame", limit=10)
    hits = search_blood_pressure_equivalence(
        index, "pressao 120/80 exame", limit=10)
    assert [h["id"] for h in hits] == [h["id"] for h in base]
    assert not any(h["blood_pressure_equivalence"] for h in hits)


def test_validation():
    index = _index()
    with pytest.raises(ValueError):
        search_blood_pressure_equivalence(index, 12)
    with pytest.raises(ValueError):
        search_blood_pressure_equivalence(index, "pressao", limit=0)
    with pytest.raises(ValueError):
        search_blood_pressure_equivalence(
            index, "pressao", ranking="nope")
    assert search_blood_pressure_equivalence(index, "") == []


def test_pre_registered_gate_passes():
    out = evaluate()
    assert out["gate_pass"] is True
    for arm in ("colloquial_query", "full_query", "word_query"):
        assert out[f"{arm}_delta"] >= 0.50
        assert out[f"{arm}_only_baseline"] == 0
