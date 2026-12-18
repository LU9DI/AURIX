"""Tests for tire-pressure psi/libras/bar/kPa equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.tire_pressure_equivalence import (
    equivalent_forms,
    search_tire_pressure_equivalence,
    transformed_queries)
from aurix.evaluation.tire_pressure_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("32 psi")
    assert "32 psi" in forms and "32psi" in forms
    assert "32 libras" in forms
    assert "2 2 bar" in forms and "2 2bar" in forms
    assert "221 kpa" in forms and "221kpa" in forms
    assert equivalent_forms("32 libras") == forms
    assert equivalent_forms("2,2 bar") == forms
    assert equivalent_forms("2.2bar") == forms
    assert equivalent_forms("221 kPa") == forms
    # Declared .0 row: integer bar form also maps back.
    assert equivalent_forms("2 bar") == \
        equivalent_forms("29 psi")
    assert "2 bar" in equivalent_forms("29 psi")
    # Off-ladder / non-bare: never snapped.
    for bad in ("31 psi", "220 kpa", "2,25 bar",
                "0 psi", "pneu 32 psi", "32", "psi"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(32) == ()


def test_transformed_psi_to_bar_kpa_libras():
    out = transformed_queries("pneu 32 psi")
    assert "pneu 2 2 bar" in out
    assert "pneu 221 kpa" in out
    assert "pneu 32 libras" in out
    assert "pneu 32 psi" not in out
    out = transformed_queries("calibragem 35psi")
    assert "calibragem 2 4 bar" in out


def test_transformed_bar_kpa_libras_to_psi():
    out = transformed_queries("pneu 2,2 bar")
    assert "pneu 32 psi" in out
    assert "pneu 221 kpa" in out
    out = transformed_queries("pneus 221 kpa")
    assert "pneus 32 psi" in out
    assert "pneus 2 2 bar" in out
    out = transformed_queries("calibrar 32 libras")
    assert "calibrar 2 2 bar" in out
    # .0 integer bar form.
    assert "pneu 29 psi" in transformed_queries(
        "pneu 2 bar")


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="2,2 bar pneu azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="pneu pneu",
                       body="pneu registro geral")
    hits = search_tire_pressure_equivalence(
        index, "pneu 32 psi", limit=10)
    rescued = [h for h in hits
               if h["tire_pressure_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == \
        "pneu 2 2 bar"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="32 psi pneu azul")
    hits = search_tire_pressure_equivalence(
        index, "pneu 32 psi", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["tire_pressure_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("psi_query", "bar_query", "kpa_query",
                "libras_query"):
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
