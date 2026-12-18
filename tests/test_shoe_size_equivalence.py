"""Tests for shoe-size BR/EU/cm/mm equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.shoe_size_equivalence import (
    equivalent_forms,
    search_shoe_size_equivalence,
    transformed_queries)
from aurix.evaluation.shoe_size_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("42 br")
    assert "42 br" in forms and "42br" in forms
    assert "tamanho 42" in forms and "42" in forms
    assert "eu 44" in forms and "44 eu" in forms
    assert "28 0 cm" in forms and "28 0cm" in forms
    assert "280 mm" in forms and "280mm" in forms
    assert equivalent_forms("eu 44") == forms
    assert equivalent_forms("28,0 cm") == forms
    assert equivalent_forms("28.0cm") == forms
    assert equivalent_forms("280mm") == forms
    assert equivalent_forms("tamanho 42") == forms
    # Declared .0 row: integer cm form also maps back.
    assert equivalent_forms("28 cm") == forms
    assert "28 cm" in forms
    # Off-table / non-bare: never snapped.
    for bad in ("32 br", "eu 48", "28,5 cm",
                "285 mm", "tenis 42 br", "42,5", "br"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(42) == ()


def test_transformed_br_to_eu_cm_mm():
    out = transformed_queries("tenis tamanho 42")
    assert "tenis eu 44" in out
    assert "tenis 28 0 cm" in out
    assert "tenis 280 mm" in out
    assert "tenis tamanho 42" not in out
    out = transformed_queries("sapato 38")
    assert "sapato eu 40" in out
    assert "sapato 25 3 cm" in out


def test_transformed_eu_cm_mm_to_br():
    out = transformed_queries("tenis eu 44")
    assert "tenis 42 br" in out
    assert "tenis tamanho 42" in out
    out = transformed_queries("calcado 25,3 cm")
    assert "calcado 38 br" in out
    assert "calcado eu 40" in out
    out = transformed_queries("chuteira 280 mm")
    assert "chuteira 42 br" in out
    # .0 integer cm form.
    assert "tenis 42 br" in transformed_queries(
        "tenis 28 cm")


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="eu 44 tenis azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="tenis tenis",
                       body="tenis registro geral")
    hits = search_shoe_size_equivalence(
        index, "tenis tamanho 42", limit=10)
    rescued = [h for h in hits
               if h["shoe_size_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == \
        "tenis 44 eu"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="42 br tenis azul")
    hits = search_shoe_size_equivalence(
        index, "tenis 42 br", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["shoe_size_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("br_query", "eu_query", "cm_query",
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
