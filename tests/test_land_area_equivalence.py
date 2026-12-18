"""Tests for land-area alqueire/hectare equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.land_area_equivalence import (
    equivalent_forms,
    search_land_area_equivalence,
    transformed_queries)
from aurix.evaluation.land_area_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("10 alqueires paulista")
    assert "10 alqueire paulista" in forms
    assert "10alqueires paulista" in forms
    assert "24 2 hectares" in forms
    assert "24 2 ha" in forms and "24 2ha" in forms
    assert "24 20 hectares" in forms  # 24,20 spelling
    # Colliding hectare value: reverse ambiguous.
    assert equivalent_forms("24,2 hectares") == ()
    assert equivalent_forms("121 ha") == ()
    # Unique hectare values reverse exactly.
    assert equivalent_forms("12,1 hectares") == \
        equivalent_forms("5 alqueires paulista")
    assert equivalent_forms("12,10 ha") == \
        equivalent_forms("5 alqueires paulista")
    assert equivalent_forms("484ha") == \
        equivalent_forms("100 alqueires mineiro")
    assert equivalent_forms("2,42 hectares") == \
        equivalent_forms("1 alqueire paulista")
    # Off-table / bare / non-bare: never snapped.
    for bad in ("7 alqueires paulista", "10 alqueires",
                "10 alqueires goiano", "30 hectares",
                "24,3 hectares", "fazenda 10 alqueires paulista",
                "10", "alqueires paulista"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(10) == ()


def test_transformed_alqueire_to_hectare():
    out = transformed_queries("fazenda 10 alqueires paulista")
    assert "fazenda 24 2 hectares" in out
    assert "fazenda 10 alqueires paulista" not in out
    out = transformed_queries("sítio 10 alqueires mineiro")
    assert "sitio 48 4 hectares" in out
    out = transformed_queries("chacara 100alqueires mineiro")
    assert "chacara 484 hectares" in out


def test_transformed_hectare_to_alqueire():
    out = transformed_queries("terra 12,1 hectares")
    assert "terra 5 alqueires paulista" in out
    out = transformed_queries("fazenda 96,8 ha")
    assert "fazenda 20 alqueires mineiro" in out
    # Colliding hectare value refused in reverse.
    assert transformed_queries("fazenda 48,4 hectares") == ()


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="24,2 hectares fazenda lote")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="fazenda fazenda",
                       body="fazenda registro geral")
    hits = search_land_area_equivalence(
        index, "fazenda 10 alqueires paulista", limit=10)
    rescued = [h for h in hits
               if h["land_area_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == \
        "fazenda 24 2 hectares"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="10 alqueires paulista fazenda lote")
    hits = search_land_area_equivalence(
        index, "fazenda 10 alqueires paulista", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["land_area_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("paulista_query", "mineiro_query",
                "hectare_query", "attached_query"):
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
