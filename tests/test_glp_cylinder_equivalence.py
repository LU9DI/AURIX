"""Tests for GLP cylinder code/mass equivalence.

pytest is absent in the staging VM, so this file also
runs standalone:
``PYTHONPATH=. python3 tests/test_glp_cylinder_equivalence.py``.
"""

from aurix.glp_cylinder_equivalence import (
    equivalent_forms,
    search_glp_cylinder_equivalence,
    transformed_queries)
from aurix.evaluation.glp_cylinder_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("p13")
    assert "p 13" in forms
    assert "13 kg" in forms and "13kg" in forms
    assert "13 quilos" in forms
    assert "13 quilogramas" in forms
    assert equivalent_forms("13 kg") == forms
    assert equivalent_forms("p 45") == \
        equivalent_forms("45kg")
    assert equivalent_forms("90 quilos") == \
        equivalent_forms("p90")
    # Undeclared / off-table / non-bare: never snapped.
    for bad in ("p7", "p2", "p10", "10 kg", "15 quilos",
                "13,5 kg", "p013", "botijao p13", "13",
                "kg"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(13) == ()


def test_transformed_code_to_mass():
    out = transformed_queries("botijao p13")
    assert "botijao 13 kg" in out
    assert "botijao p13" not in out
    out = transformed_queries("gás p 45")
    assert "gas 45kg" in out
    out = transformed_queries("vasilhame p90 cozinha")
    assert "vasilhame 90 quilos cozinha" in out


def test_transformed_mass_to_code():
    out = transformed_queries("botijao 13 kg")
    assert "botijao p13" in out
    out = transformed_queries("glp 8kg")
    assert "glp p8" in out
    out = transformed_queries("cozinha 20 quilogramas")
    assert "cozinha p20" in out


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="13 kg botijao lote")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="botijao botijao",
                       body="botijao registro geral")
    hits = search_glp_cylinder_equivalence(
        index, "botijao p13", limit=10)
    rescued = [h for h in hits
               if h["glp_cylinder_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == \
        "botijao 13 kg"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="p13 botijao lote")
    hits = search_glp_cylinder_equivalence(
        index, "botijao p13", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["glp_cylinder_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("code_query", "mass_query",
                "spaced_code_query", "quilos_query"):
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
