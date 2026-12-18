"""Tests for weekday equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.weekday_equivalence import (
    equivalent_forms, search_weekday_equivalence,
    transformed_queries)
from aurix.evaluation.weekday_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("segunda feira") == (
        "segunda feira", "segunda", "seg")
    assert equivalent_forms("SEG") == equivalent_forms(
        "segunda")
    assert equivalent_forms("terça-feira") == (
        "terca feira", "terca", "ter")
    assert equivalent_forms("sábado") == ("sabado", "sab")
    assert equivalent_forms("dom") == ("domingo", "dom")
    # Off-table: never snapped.
    assert equivalent_forms("mon") == ()
    assert equivalent_forms("segundas") == ()
    assert equivalent_forms("horario segunda") == ()
    assert equivalent_forms(2) == ()


def test_transformed_full_to_abbrev():
    assert transformed_queries("horario segunda feira") == (
        "horario segunda", "horario seg")
    assert transformed_queries("aula terca feira") == (
        "aula terca", "aula ter")
    assert transformed_queries("plantao sabado") == (
        "plantao sab",)


def test_transformed_abbrev_to_full():
    assert transformed_queries("horario seg") == (
        "horario segunda feira", "horario segunda")
    assert transformed_queries("escala dom") == (
        "escala domingo",)
    assert transformed_queries("reuniao sex") == (
        "reuniao sexta feira", "reuniao sexta")


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="seg horario azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="horario horario",
                       body="horario registro geral")
    hits = search_weekday_equivalence(
        index, "horario segunda feira", limit=10)
    rescued = [h for h in hits if h["weekday_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "horario seg"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="segunda feira horario azul")
    hits = search_weekday_equivalence(
        index, "horario segunda feira", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["weekday_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("full_query", "abbrev_query", "bare_query"):
        assert report[arm]["delta"] >= 0.50
        assert report[arm]["only_baseline"] == 0
    for arm in ("correct", "nonsense", "guard"):
        assert report[arm]["identical"] == report[arm]["n"]


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"{len(tests)}/{len(tests)} tests pass")
