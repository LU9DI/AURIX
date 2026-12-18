"""Tests for culinary-measure equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.culinary_measure_equivalence import (
    equivalent_forms, search_culinary_measure_equivalence,
    transformed_queries)
from aurix.evaluation.culinary_measure_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("colher de sopa") == (
        "colher de sopa", "uma colher de sopa",
        "tres colheres de cha", "15 ml")
    assert equivalent_forms("15 ml") == equivalent_forms(
        "colher de sopa")
    assert equivalent_forms("xícara")[-1] == "240 ml"
    assert equivalent_forms("meia xicara") == (
        "meia xicara", "120 ml")
    assert equivalent_forms("2 colheres de cha")[-1] == (
        "10 ml")
    assert equivalent_forms("15ml")[-1] == "15 ml"
    assert equivalent_forms("15 mililitros")[-1] == "15 ml"
    assert equivalent_forms("20 ml") == ()
    assert equivalent_forms("colher de cafe") == ()
    assert equivalent_forms("colher de sopa de acucar") == ()
    assert equivalent_forms(15) == ()


def test_transformed_word_to_numeric():
    out = transformed_queries("colher de sopa de acucar")
    assert "15 ml acucar" in out
    assert "tres colheres de cha de acucar" in out
    assert "colher de sopa de acucar" not in out


def test_transformed_numeric_to_word_inserts_de():
    out = transformed_queries("15 ml de acucar")
    assert "colher de sopa de acucar" in out
    out = transformed_queries("240 ml farinha")
    assert "xicara de farinha" in out
    assert "meia xicara de farinha" not in out


def test_transformed_context_licenses_ml():
    # Unknown ingredient + culinary context token: allowed.
    out = transformed_queries("receita 15 ml de essencia")
    assert "receita colher de sopa de essencia" in out
    # Same without context: refused.
    assert transformed_queries("15 ml de essencia") == ()


def test_transformed_prefix_terms_kept():
    out = transformed_queries(
        "bolo meia xicara de farinha de trigo")
    assert "bolo 120 ml farinha de trigo" in out


def test_guard_queries_untouched():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards():
    for query in ("colher de sopa de que",
                  "15 ml de que",
                  "xicara de sopa",
                  "duas colheres de sopa de remedio",
                  "jogo de talheres colher de sopa de acucar",
                  "colheres de sopa de acucar",
                  "1,5 xicara de farinha",
                  "15 ml de acucar e 30 ml de leite",
                  "15-30 ml de acucar",
                  "colher de sopa de acucar caixa 3",
                  "xicara", "acucar", ""):
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register("syn", f"repeater-{i}",
                       title="acucar acucar",
                       body="acucar registro geral")
    index.register("syn", "target", title="registro",
                   body="15 ml de acucar")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_culinary_measure_equivalence(
        index, "colher de sopa de acucar", limit=10)
    rescued = [h for h in hits
               if h["culinary_measure_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"] == "15 ml acucar"
    assert len(hits) <= 10
    # Cap: at most floor(10*3/10)=3 rescued over baseline.
    assert len(rescued) <= 3


def test_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "target", title="registro",
                   body="colher de sopa de acucar acucar")
    index.register("syn", "numeric", title="registro",
                   body="15 ml de acucar")
    hits = search_culinary_measure_equivalence(
        index, "colher de sopa de acucar", limit=10)
    baseline = index.search(
        "colher de sopa de acucar", limit=10)
    assert [h["id"] for h in hits] == [
        h["id"] for h in baseline]
    assert hits[0]["id"] == "target"
    assert not any(
        h["culinary_measure_equivalence"] for h in hits)
    hits = search_culinary_measure_equivalence(
        index, "15 ml de acucar", limit=10,
        candidates="and")
    assert [h["id"] for h in hits] == ["numeric"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_culinary_measure_equivalence(
                index, "colher de sopa de acucar", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("word_query", "numeric_query"):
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
