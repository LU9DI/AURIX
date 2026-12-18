"""Tests for engine-power cv/kW/hp equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.power_unit_equivalence import (
    equivalent_forms,
    search_power_unit_equivalence,
    transformed_queries)
from aurix.evaluation.power_unit_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("100 cv")
    assert "100 cv" in forms and "100cv" in forms
    assert "73 5 kw" in forms and "73 5kw" in forms
    assert "98 6 hp" in forms
    assert equivalent_forms("73,5 kw") == forms
    assert equivalent_forms("73.5kW") == forms
    assert equivalent_forms("98,6 hp") == forms
    # Declared .0 row: integer form also maps back.
    assert equivalent_forms("103 kw") == \
        equivalent_forms("140 cv")
    assert "103 kw" in equivalent_forms("140 cv")
    # Off-ladder / non-bare: never snapped.
    for bad in ("101 cv", "73,6 kw", "99 hp", "0 cv",
                "potencia 100 cv", "100", "cv"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(100) == ()


def test_transformed_cv_to_kw_hp():
    out = transformed_queries("potencia 100 cv")
    assert "potencia 73 5 kw" in out
    assert "potencia 98 6 hp" in out
    assert "potencia 100cv" in out
    assert "potencia 100 cv" not in out
    out = transformed_queries("motor 200cv")
    assert "motor 147 1 kw" in out


def test_transformed_kw_hp_to_cv():
    out = transformed_queries("potencia 73,5 kw")
    assert "potencia 100 cv" in out
    assert "potencia 98 6 hp" in out
    out = transformed_queries("carro 98,6 hp")
    assert "carro 100 cv" in out
    assert "carro 73 5 kw" in out
    # .0 integer kW form.
    assert "potencia 140 cv" in transformed_queries(
        "potencia 103 kw")


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="73,5 kw potencia azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="potencia potencia",
                       body="potencia registro geral")
    hits = search_power_unit_equivalence(
        index, "potencia 100 cv", limit=10)
    rescued = [h for h in hits
               if h["power_unit_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == \
        "potencia 73 5 kw"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="100 cv potencia azul")
    hits = search_power_unit_equivalence(
        index, "potencia 100 cv", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["power_unit_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("cv_query", "kw_query", "hp_query"):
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
