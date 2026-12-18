"""Tests for foreign currency name/code equivalence.

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.foreign_currency_code_equivalence import (
    equivalent_forms,
    search_foreign_currency_code_equivalence,
    transformed_queries)
from aurix.evaluation.foreign_currency_code_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("dolar americano") == (
        "dolar americano", "usd")
    assert equivalent_forms("USD") == equivalent_forms(
        "dólar americano")
    assert equivalent_forms("iene japones") == (
        "iene japones", "iene", "jpy")
    assert equivalent_forms("iene") == equivalent_forms("jpy")
    assert equivalent_forms("gbp") == ("libra esterlina", "gbp")
    # Bare ambiguous / off-table: never snapped.
    for bad in ("dolar", "peso", "libra", "franco", "coroa",
                "yuan", "rublo russo", "xxx", "cotacao usd"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(2) == ()


def test_transformed_name_to_code():
    assert transformed_queries("cotacao dolar americano") == (
        "cotacao usd",)
    assert transformed_queries("cambio libra esterlina") == (
        "cambio gbp",)
    assert transformed_queries("moeda iene japones") == (
        "moeda iene", "moeda jpy")
    assert transformed_queries("forex euro") == ("forex eur",)


def test_transformed_code_to_name():
    assert transformed_queries("cotacao usd") == (
        "cotacao dolar americano",)
    assert transformed_queries("cambio gbp") == (
        "cambio libra esterlina",)
    assert transformed_queries("moeda jpy") == (
        "moeda iene japones", "moeda iene")
    assert transformed_queries("conversao sek") == (
        "conversao coroa sueca",)


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="usd cotacao azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="cotacao cotacao",
                       body="cotacao registro geral")
    hits = search_foreign_currency_code_equivalence(
        index, "cotacao dolar americano", limit=10)
    rescued = [h for h in hits
               if h["foreign_currency_code_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "cotacao usd"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="dolar americano cotacao azul")
    hits = search_foreign_currency_code_equivalence(
        index, "cotacao dolar americano", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["foreign_currency_code_equivalence"] is False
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
