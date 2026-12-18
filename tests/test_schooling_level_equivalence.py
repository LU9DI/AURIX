"""Tests for schooling-level equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.schooling_level_equivalence import (
    equivalent_forms, search_schooling_level_equivalence,
    transformed_queries)
from aurix.evaluation.schooling_level_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("segundo grau") == (
        "segundo grau", "2o grau", "2 grau",
        "ensino medio")
    assert equivalent_forms("ensino médio") == (
        equivalent_forms("2º grau"))
    assert "ensino fundamental" in equivalent_forms(
        "primeiro grau")
    assert "nivel superior" in equivalent_forms(
        "terceiro grau")
    assert equivalent_forms("quarto grau") == ()
    assert equivalent_forms("ensino tecnico") == ()
    assert equivalent_forms("vaga segundo grau") == ()
    assert equivalent_forms(2) == ()


def test_transformed_old_to_new():
    out = transformed_queries("segundo grau completo")
    assert "ensino medio completo" in out
    assert "segundo grau completo" not in out
    assert ("vaga ensino fundamental incompleto"
            in transformed_queries(
                "vaga primeiro grau incompleto"))


def test_transformed_new_to_old():
    out = transformed_queries("ensino superior completo")
    assert "terceiro grau completo" in out
    assert "nivel superior completo" in out
    assert ("escolaridade 2o grau"
            in transformed_queries(
                "escolaridade ensino medio"))


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="ensino medio completo azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="completo completo",
                       body="completo registro geral")
    hits = search_schooling_level_equivalence(
        index, "segundo grau completo", limit=10)
    rescued = [h for h in hits
               if h["schooling_level_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == (
        "ensino medio completo")
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="ensino medio completo azul")
    hits = search_schooling_level_equivalence(
        index, "ensino medio completo", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["schooling_level_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("old_query", "new_query"):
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
