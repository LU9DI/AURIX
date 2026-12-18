"""Tests for ring-size aro/mm/cm equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.ring_size_equivalence import (
    equivalent_forms,
    search_ring_size_equivalence,
    transformed_queries)
from aurix.evaluation.ring_size_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("aro 18")
    assert "aro 18" in forms and "18 aro" in forms
    assert "tamanho 18" in forms and "18" in forms
    assert "58 mm" in forms and "58mm" in forms
    assert "circunferencia 58 mm" in forms
    assert "5 8 cm" in forms and "5 8cm" in forms
    assert equivalent_forms("58 mm") == forms
    assert equivalent_forms("58mm") == forms
    assert equivalent_forms("circunferencia 58 mm") == forms
    assert equivalent_forms("5,8 cm") == forms
    assert equivalent_forms("5.8cm") == forms
    assert equivalent_forms("tamanho 18") == forms
    # Declared .0 row: integer cm form also maps back.
    assert "6 cm" in equivalent_forms("aro 20")
    assert equivalent_forms("6 cm") == \
        equivalent_forms("aro 20")
    # Off-table / non-bare: never snapped.
    for bad in ("aro 7", "aro 31", "47 mm", "71 mm",
                "anel aro 18", "aro 18,5", "aro"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(18) == ()


def test_transformed_aro_to_mm_cm():
    out = transformed_queries("anel aro 18")
    assert "anel 58 mm" in out
    assert "anel 5 8 cm" in out
    assert "anel aro 18" not in out
    out = transformed_queries("alianca tamanho 20")
    assert "alianca 60 mm" in out
    assert "alianca 6 0 cm" in out
    assert "alianca 6 cm" in out


def test_transformed_mm_cm_to_aro():
    out = transformed_queries("anel 58 mm")
    assert "anel aro 18" in out
    assert "anel tamanho 18" in out
    out = transformed_queries("alianca 5,8 cm")
    assert "alianca aro 18" in out
    assert "alianca 58 mm" in out
    # .0 integer cm form.
    assert "anel aro 20" in transformed_queries(
        "anel 6 cm")
    # Bare size with ring context.
    assert "anel 58 mm" in transformed_queries("anel 18")


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="58 mm anel dourado")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="anel anel",
                       body="anel registro geral")
    hits = search_ring_size_equivalence(
        index, "anel aro 18", limit=10)
    rescued = [h for h in hits
               if h["ring_size_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == \
        "anel 58 mm"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="aro 18 anel dourado")
    hits = search_ring_size_equivalence(
        index, "anel aro 18", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["ring_size_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("aro_query", "mm_query", "cm_query",
                "bare_query"):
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
