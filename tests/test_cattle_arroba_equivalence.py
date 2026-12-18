"""Tests for cattle arroba/kg equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.cattle_arroba_equivalence import (
    equivalent_forms,
    search_cattle_arroba_equivalence,
    transformed_queries)
from aurix.evaluation.cattle_arroba_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("18 arrobas")
    assert "18 arroba" in forms and "18arrobas" in forms
    assert "270 kg" in forms and "270kg" in forms
    assert "270 quilos" in forms
    assert "270 quilogramas" in forms
    assert equivalent_forms("270 kg") == forms
    assert equivalent_forms("270kg") == forms
    assert equivalent_forms("270 quilos") == forms
    assert equivalent_forms("6 arrobas") == \
        equivalent_forms("90 kg")
    assert equivalent_forms("22 arrobas") == \
        equivalent_forms("330 quilogramas")
    # Off-table / non-bare: never snapped.
    for bad in ("13 arrobas", "21 arrobas", "200 kg",
                "272 kg", "16,5 arrobas", "boi 18 arrobas",
                "18", "18@", "arrobas"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(18) == ()


def test_transformed_arroba_to_kg():
    out = transformed_queries("boi 18 arrobas")
    assert "boi 270 kg" in out
    assert "boi 270 quilos" in out
    assert "boi 18 arrobas" not in out
    out = transformed_queries("carcaça de novilho 16 arrobas")
    assert "carcaca de novilho 240 kg" in out


def test_transformed_kg_to_arroba():
    out = transformed_queries("nelore 270 kg")
    assert "nelore 18 arrobas" in out
    out = transformed_queries("vaca 225 quilos")
    assert "vaca 15 arrobas" in out
    out = transformed_queries("frigorifico 300kg")
    assert "frigorifico 20 arrobas" in out


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="270 kg boi lote")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="boi boi",
                       body="boi registro geral")
    hits = search_cattle_arroba_equivalence(
        index, "boi 18 arrobas", limit=10)
    rescued = [h for h in hits
               if h["cattle_arroba_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "boi 270 kg"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="18 arrobas boi lote")
    hits = search_cattle_arroba_equivalence(
        index, "boi 18 arrobas", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["cattle_arroba_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("arroba_query", "kg_query",
                "quilos_query", "attached_query"):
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
