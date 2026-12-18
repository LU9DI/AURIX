"""Opt-in PT-BR clock-time equivalence; default untouched."""

from aurix.clock_time_equivalence import (
    equivalent_forms, search_clock_time_equivalence,
    transformed_queries)
from aurix.content_index import ContentIndex
from aurix.evaluation.clock_time_equivalence import evaluate


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="14h30 reuniao",
                   body="reuniao registro")
    index.register("s", "b", title="9:15 aula",
                   body="aula registro")
    for i in range(30):
        index.register("s", f"r{i}",
                       title="reuniao reuniao reuniao",
                       body="reuniao contexto")
    return index


def test_equivalent_forms_exact_time():
    forms = equivalent_forms(14 * 60 + 30)
    assert "14 30" in forms and "14h30" in forms
    assert "14 horas e 30 minutos" in forms
    assert "2h30 da tarde" in forms
    assert "meio dia" in equivalent_forms(12 * 60)
    assert "meia noite" in equivalent_forms(0)
    assert equivalent_forms(24 * 60) == ()
    assert equivalent_forms(-1) == ()


def test_transformed_all_directions():
    assert "14h30 reuniao" in transformed_queries(
        "14:30 reuniao")
    assert "14h30 reuniao" in transformed_queries(
        "14 horas e 30 minutos reuniao")
    assert "14h30 reuniao" in transformed_queries(
        "2h30 da tarde reuniao")
    assert "9 15 aula" in transformed_queries("9h15 aula")
    assert "12h reuniao" in transformed_queries(
        "ao meio-dia reuniao")
    assert "14h30 reuniao" in transformed_queries(
        "as 14 horas e 30 minutos reuniao")


def test_guards_refuse():
    for q in ("25h30 reuniao", "14h75 reuniao",
              "14:30:15 reuniao", "2 horas de espera reuniao",
              "durante 2 horas reuniao", "placar 14:30 reuniao",
              "13h30 da tarde reuniao", "12h30 da manha reuniao",
              "14.30 reuniao", "meio dia reuniao",
              "2 horas reuniao", "1h30 da noite reuniao",
              "14h30 de voo reuniao", "reuniao"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_clock_time_equivalence(
        _index(), "14:30 reuniao", limit=10)
    rescued = [h for h in hits if h["clock_time_equivalence"]]
    assert [h["id"] for h in rescued] == ["a"]
    assert rescued[0]["transformed_query"] == "14h30 reuniao"
    assert len(hits) <= 10


def test_working_and_query_untouched():
    index = _index()
    base = index.search("14h30 reuniao", limit=10)
    hits = search_clock_time_equivalence(
        index, "14h30 reuniao", limit=10)
    assert all(not h["clock_time_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_clock_time_equivalence(index, "reuniao", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
