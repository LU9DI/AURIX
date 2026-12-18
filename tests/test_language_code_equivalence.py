"""Tests for language name/code equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.language_code_equivalence import (
    equivalent_forms,
    search_language_code_equivalence,
    transformed_queries)
from aurix.evaluation.language_code_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("portugues") == (
        "portugues", "pt")
    assert equivalent_forms("PT") == equivalent_forms(
        "português")
    assert equivalent_forms("alemao") == ("alemao", "de")
    assert equivalent_forms("ja") == equivalent_forms(
        "japonês")
    assert equivalent_forms("hi") == ("hindi", "hi")
    # Off-table / non-bare: never snapped.
    for bad in ("sueco", "sv", "polones", "xx",
                "idioma pt", "portugues brasileiro"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(2) == ()


def test_transformed_name_to_code():
    assert transformed_queries("idioma portugues") == (
        "idioma pt",)
    assert transformed_queries("legenda inglês") == (
        "legenda en",)
    assert transformed_queries("traducao japones") == (
        "traducao ja",)
    assert transformed_queries("dublagem alemao") == (
        "dublagem de",)


def test_transformed_code_to_name():
    assert transformed_queries("idioma pt") == (
        "idioma portugues",)
    assert transformed_queries("legenda en") == (
        "legenda ingles",)
    assert transformed_queries("traducao ja") == (
        "traducao japones",)
    assert transformed_queries("lingua zh") == (
        "lingua chines",)


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="pt idioma azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="idioma idioma",
                       body="idioma registro geral")
    hits = search_language_code_equivalence(
        index, "idioma portugues", limit=10)
    rescued = [h for h in hits
               if h["language_code_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "idioma pt"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="portugues idioma azul")
    hits = search_language_code_equivalence(
        index, "idioma portugues", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["language_code_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("name_query", "code_query"):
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
