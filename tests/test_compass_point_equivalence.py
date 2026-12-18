"""Tests for compass-point equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.compass_point_equivalence import (
    equivalent_forms, search_compass_point_equivalence,
    transformed_queries)
from aurix.evaluation.compass_point_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("nordeste") == ("nordeste", "ne")
    assert equivalent_forms("NE") == equivalent_forms("nordeste")
    assert equivalent_forms("leste") == ("leste", "l")
    assert equivalent_forms("norte") == ("norte", "n")
    assert equivalent_forms("sul") == ("sul", "s")
    # Off-table: function-word collisions, never snapped.
    assert equivalent_forms("sudeste") == ()
    assert equivalent_forms("se") == ()
    assert equivalent_forms("oeste") == ()
    assert equivalent_forms("no") == ()
    assert equivalent_forms("vento norte") == ()
    assert equivalent_forms(2) == ()


def test_transformed_word_to_abbrev():
    assert transformed_queries("vento nordeste") == ("vento ne",)
    assert transformed_queries("direção leste") == ("direcao l",)
    assert transformed_queries("rumo norte") == ("rumo n",)


def test_transformed_abbrev_to_word():
    assert transformed_queries("vento NE") == ("vento nordeste",)
    assert transformed_queries("bussola s") == ("bussola sul",)
    assert transformed_queries("coordenada L") == (
        "coordenada leste",)


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="ne vento azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="vento vento",
                       body="vento registro geral")
    hits = search_compass_point_equivalence(
        index, "vento nordeste", limit=10)
    rescued = [h for h in hits
               if h["compass_point_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "vento ne"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="nordeste vento azul")
    hits = search_compass_point_equivalence(
        index, "vento nordeste", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["compass_point_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("word_query", "abbrev_query"):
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
