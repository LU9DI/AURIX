"""Tests for chemical-formula equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.chemical_formula_equivalence import (
    equivalent_forms, search_chemical_formula_equivalence,
    transformed_queries)
from aurix.evaluation.chemical_formula_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("agua") == ("agua", "h2o")
    assert equivalent_forms("H2O") == equivalent_forms("agua")
    assert equivalent_forms("dioxido de carbono") == (
        "dioxido de carbono", "co2")
    assert equivalent_forms("cloreto de sodio") == (
        "cloreto de sodio", "nacl")
    assert equivalent_forms("acido sulfurico") == (
        "acido sulfurico", "h2so4")
    # Off-table: never snapped.
    assert equivalent_forms("ozonio") == ()
    assert equivalent_forms("o3") == ()
    assert equivalent_forms("sal") == ()
    assert equivalent_forms("formula agua") == ()
    assert equivalent_forms(2) == ()


def test_transformed_name_to_formula():
    assert transformed_queries("formula da agua") == (
        "formula da h2o",)
    assert transformed_queries(
        "composto dioxido de carbono") == ("composto co2",)
    assert transformed_queries("molecula de metano") == (
        "molecula de ch4",)


def test_transformed_formula_to_name():
    assert transformed_queries("formula h2o") == (
        "formula agua",)
    assert transformed_queries("composto co2") == (
        "composto dioxido de carbono",)
    assert transformed_queries("substancia nacl") == (
        "substancia cloreto de sodio",)


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="h2o formula azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="formula formula",
                       body="formula registro geral")
    hits = search_chemical_formula_equivalence(
        index, "formula agua", limit=10)
    rescued = [h for h in hits
               if h["chemical_formula_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "formula h2o"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="agua formula azul")
    hits = search_chemical_formula_equivalence(
        index, "formula agua", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["chemical_formula_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("name_query", "formula_query"):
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
