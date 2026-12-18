"""Tests for airport-code equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.airport_code_equivalence import (
    equivalent_forms, search_airport_code_equivalence,
    transformed_queries)
from aurix.evaluation.airport_code_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("guarulhos") == ("guarulhos", "gru")
    assert equivalent_forms("GRU") == equivalent_forms("guarulhos")
    assert equivalent_forms("santos dumont") == (
        "santos dumont", "sdu")
    assert equivalent_forms("galeão") == ("galeao", "gig")
    assert equivalent_forms("florianopolis") == (
        "florianopolis", "fln")
    # Off-table: never snapped.
    assert equivalent_forms("brasilia") == ()
    assert equivalent_forms("bsb") == ()
    assert equivalent_forms("mao") == ()
    assert equivalent_forms("aeroporto guarulhos") == ()
    assert equivalent_forms(2) == ()


def test_transformed_name_to_code():
    assert transformed_queries("aeroporto guarulhos") == (
        "aeroporto gru",)
    assert transformed_queries("voo congonhas") == ("voo cgh",)
    assert transformed_queries(
        "embarque santos dumont") == ("embarque sdu",)


def test_transformed_code_to_name():
    assert transformed_queries("aeroporto gru") == (
        "aeroporto guarulhos",)
    assert transformed_queries("terminal gig") == (
        "terminal galeao",)
    assert transformed_queries("destino fln") == (
        "destino florianopolis",)


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="gru aeroporto azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="aeroporto aeroporto",
                       body="aeroporto registro geral")
    hits = search_airport_code_equivalence(
        index, "aeroporto guarulhos", limit=10)
    rescued = [h for h in hits
               if h["airport_code_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "aeroporto gru"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="guarulhos aeroporto azul")
    hits = search_airport_code_equivalence(
        index, "aeroporto guarulhos", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["airport_code_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("name_query", "code_query"):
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
