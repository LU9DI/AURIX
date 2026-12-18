"""Tests for clothing-size equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.clothing_size_equivalence import (
    equivalent_forms, search_clothing_size_equivalence,
    transformed_queries)
from aurix.evaluation.clothing_size_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("m") == ("m", "40")
    assert equivalent_forms("40") == ("m", "40")
    assert equivalent_forms("PP") == ("pp", "36")
    assert equivalent_forms("xgg") == ("xgg", "48")
    assert equivalent_forms("34") == ()
    assert equivalent_forms("xxg") == ()
    assert equivalent_forms("blusa m") == ()
    assert equivalent_forms(40) == ()


def test_transformed_letter_to_numeric():
    assert transformed_queries("blusa m azul") == (
        "blusa 40 azul",)
    assert transformed_queries("comprar vestido gg") == (
        "comprar vestido 44",)


def test_transformed_numeric_to_letter():
    assert transformed_queries("calça 38 jeans") == (
        "calca p jeans",)
    assert transformed_queries("saia tamanho 42") == (
        "saia tamanho g",)
    assert transformed_queries("blusa tam m") == (
        "blusa tam 40",)


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries("tamanho 40") == ()
    assert transformed_queries("m") == ()
    assert transformed_queries(None) == ()


def test_rescue_only_when_and_empty():
    index = TinyIndex()
    for i in range(30):
        index.register("syn", f"rep-{i}", title="blusa blusa",
                       body="blusa registro")
    index.register("syn", "target", title="registro",
                   body="blusa 40 azul")
    hits = search_clothing_size_equivalence(
        index, "blusa m", limit=10)
    rescued = [h for h in hits
               if h["clothing_size_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"] == "blusa 40"
    assert len(hits) <= 10
    # Working AND query: untouched, no annotation true.
    hits = search_clothing_size_equivalence(
        index, "blusa 40", limit=10)
    baseline = index.search("blusa 40", limit=10)
    assert [h["id"] for h in hits] == [
        h["id"] for h in baseline]
    assert not any(h["clothing_size_equivalence"]
                   for h in hits)


def test_validation():
    index = TinyIndex()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_clothing_size_equivalence(
                index, "blusa m", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("letter_query", "numeric_query"):
        assert report[arm]["delta"] >= 0.50
        assert report[arm]["only_baseline"] == 0
    for arm in ("correct", "nonsense", "guard"):
        assert report[arm]["identical"] == report[arm]["n"]


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"{len(tests)}/{len(tests)} test functions pass "
          f"(incl. {len(GUARD_QUERIES)} guard cases)")
