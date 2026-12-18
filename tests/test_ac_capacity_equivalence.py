"""Tests for AC capacity BTU/TR/kcal equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.ac_capacity_equivalence import (
    equivalent_forms,
    search_ac_capacity_equivalence,
    transformed_queries)
from aurix.evaluation.ac_capacity_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("12000 btus")
    assert "12000 btu" in forms and "12000btus" in forms
    assert "12 mil btus" in forms
    assert "12 000 btus" in forms
    assert "1 tr" in forms and "1tr" in forms
    assert "1 tonelada refrigeracao" in forms
    assert "1 tonelada de refrigeracao" in forms
    assert "3024 kcal" in forms
    assert "3024 kcal h" in forms
    assert equivalent_forms("12 mil btus") == forms
    assert equivalent_forms("12.000 btus") == forms
    assert equivalent_forms("1 tr") == forms
    assert equivalent_forms("1 tonelada de refrigeracao") \
        == forms
    assert equivalent_forms("3024 kcal/h") == forms
    # Decimal TR row, comma and dot.
    assert "1 5 tr" in equivalent_forms("18000 btus")
    assert equivalent_forms("1,5 tr") == \
        equivalent_forms("18000 btus")
    assert equivalent_forms("1.5tr") == \
        equivalent_forms("18000 btus")
    assert equivalent_forms("0,75 tr") == \
        equivalent_forms("9000 btus")
    # Off-table / non-bare: never snapped.
    for bad in ("7000 btus", "10000 btus", "22000 btus",
                "1,2 tr", "3000 kcal", "split 12000 btus",
                "12000", "1 tonelada", "btus"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(12000) == ()


def test_transformed_btu_to_tr_kcal():
    out = transformed_queries("ar condicionado 12000 btus")
    assert "ar condicionado 1 tr" in out
    assert "ar condicionado 3024 kcal h" in out
    assert "ar condicionado 12000 btus" not in out
    out = transformed_queries("split 12 mil btus")
    assert "split 1 tr" in out
    assert "split 12000 btus" in out


def test_transformed_tr_kcal_to_btu():
    out = transformed_queries("split 1,5 tr")
    assert "split 18000 btus" in out
    assert "split 18 mil btus" in out
    out = transformed_queries("cassete 9072 kcal/h")
    assert "cassete 36000 btus" in out
    assert "cassete 3 tr" in out
    out = transformed_queries(
        "vrf 2 tonelada de refrigeracao")
    assert "vrf 24000 btus" in out


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="1 tr split inverter")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="split split",
                       body="split registro geral")
    hits = search_ac_capacity_equivalence(
        index, "split 12000 btus", limit=10)
    rescued = [h for h in hits
               if h["ac_capacity_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "split 1 tr"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="12000 btus split inverter")
    hits = search_ac_capacity_equivalence(
        index, "split 12000 btus", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["ac_capacity_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("btu_query", "tr_query", "kcal_query",
                "mil_query"):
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
