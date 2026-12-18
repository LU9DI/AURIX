"""Tests for collective-quantity equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.collective_quantity_equivalence import (
    equivalent_forms, search_collective_quantity_equivalence,
    transformed_queries)
from aurix.evaluation.collective_quantity_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("duzia") == (
        "duzia", "uma duzia", "12")
    assert equivalent_forms("12") == equivalent_forms("dúzia")
    assert equivalent_forms("meia dúzia")[ -1] == "6"
    assert equivalent_forms("2 duzias")[-1] == "24"
    assert equivalent_forms("cinco dezenas") == (
        "meia centena", "cinco dezenas", "50")
    assert equivalent_forms("13") == ()
    assert equivalent_forms("quatro centenas") == ()
    assert equivalent_forms("duzia de ovos") == ()
    assert equivalent_forms(12) == ()


def test_transformed_word_to_numeric():
    out = transformed_queries("duzia de ovos")
    assert "12 ovos" in out
    assert "uma duzia de ovos" in out
    assert "duzia de ovos" not in out


def test_transformed_numeric_to_word_inserts_de():
    out = transformed_queries("12 ovos")
    assert "duzia de ovos" in out
    assert "uma duzia de ovos" in out


def test_transformed_no_de_word_keeps_no_de():
    out = transformed_queries("duzia ovos")
    assert "12 ovos" in out
    assert "uma duzia ovos" in out
    assert all(" de " not in q for q in out)


def test_transformed_prefix_terms_kept():
    out = transformed_queries("preco duzia de ovos caipira")
    assert "preco 12 ovos caipira" in out


def test_guard_queries_untouched():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards():
    for query in ("12 de ovos", "duzia de que",
                  "1/2 duzia de ovos", "12-24 ovos",
                  "12 ovos caixa 3", "7 duzias de ovos",
                  "100 litros", "50 graus",
                  "duzia", "ovos", ""):
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register("syn", f"repeater-{i}",
                       title="ovos ovos",
                       body="ovos registro geral")
    index.register("syn", "target", title="registro",
                   body="12 ovos")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_collective_quantity_equivalence(
        index, "duzia de ovos", limit=10)
    rescued = [h for h in hits
               if h["collective_quantity_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"] == "12 ovos"
    assert len(hits) <= 10
    # Cap: at most floor(10*3/10)=3 rescued over baseline.
    assert len(rescued) <= 3


def test_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "target", title="registro",
                   body="duzia de ovos ovos")
    index.register("syn", "numeric", title="registro",
                   body="12 ovos")
    hits = search_collective_quantity_equivalence(
        index, "duzia de ovos", limit=10)
    baseline = index.search("duzia de ovos", limit=10)
    assert [h["id"] for h in hits] == [
        h["id"] for h in baseline]
    assert hits[0]["id"] == "target"
    assert not any(
        h["collective_quantity_equivalence"] for h in hits)
    hits = search_collective_quantity_equivalence(
        index, "12 ovos", limit=10, candidates="and")
    assert [h["id"] for h in hits] == ["numeric"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_collective_quantity_equivalence(
                index, "duzia de ovos", **kwargs)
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
