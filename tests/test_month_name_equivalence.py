"""Tests for month name/number equivalence.

pytest is absent in the staging VM, so this file also
runs standalone:
``PYTHONPATH=. python3 tests/test_month_name_equivalence.py``.
"""

from aurix.month_name_equivalence import (
    equivalent_forms,
    search_month_name_equivalence,
    transformed_queries)
from aurix.evaluation.month_name_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("janeiro")
    assert forms == ("janeiro", "jan", "mes 1", "mes 01")
    assert equivalent_forms("jan") == forms
    assert equivalent_forms("mes 1") == forms
    assert equivalent_forms("mes 01") == forms
    assert equivalent_forms("março") == \
        ("marco", "mar", "mes 3", "mes 03")
    assert equivalent_forms("dezembro") == \
        ("dezembro", "dez", "mes 12")
    # Off-table / bare number / non-bare: no snap.
    for bad in ("mes 13", "mes 0", "mes 00", "mes 001",
                "1", "janero", "relatorio janeiro"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(1) == ()


def test_transformed_name_to_number():
    out = transformed_queries("relatorio janeiro")
    assert "relatorio mes 1" in out
    assert "relatorio jan" in out
    assert "relatorio janeiro" not in out
    out = transformed_queries("relatório março")
    assert "relatorio mes 3" in out
    out = transformed_queries("mes janeiro")
    assert "mes jan" in out


def test_transformed_number_and_abbrev_to_name():
    out = transformed_queries("relatorio mes 1")
    assert "relatorio janeiro" in out
    out = transformed_queries("agenda jan")
    assert "agenda janeiro" in out
    out = transformed_queries("vencimento janeiro 2024")
    assert "vencimento mes 1 2024" in out


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="mes 1 relatorio lote")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="relatorio relatorio",
                       body="relatorio registro geral")
    hits = search_month_name_equivalence(
        index, "relatorio janeiro", limit=10)
    rescued = [h for h in hits
               if h["month_name_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == \
        "relatorio mes 1"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="janeiro relatorio lote")
    hits = search_month_name_equivalence(
        index, "relatorio janeiro", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["month_name_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("name_query", "abbrev_query",
                "numeric_query", "year_query"):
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
