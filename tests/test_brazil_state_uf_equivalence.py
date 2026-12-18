"""Tests for Brazil state/UF equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.brazil_state_uf_equivalence import (
    equivalent_forms, search_brazil_state_uf_equivalence,
    transformed_queries)
from aurix.evaluation.brazil_state_uf_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("sao paulo") == (
        "sao paulo", "sp")
    assert equivalent_forms("SP") == equivalent_forms(
        "são paulo")
    assert equivalent_forms("mato grosso do sul") == (
        "mato grosso do sul", "ms")
    assert equivalent_forms("mg") == (
        "minas gerais", "mg")
    # Excluded/off-table: never snapped.
    assert equivalent_forms("para") == ()
    assert equivalent_forms("pa") == ()
    assert equivalent_forms("sergipe") == ()
    assert equivalent_forms("se") == ()
    assert equivalent_forms("tocantins") == ()
    assert equivalent_forms("xx") == ()
    assert equivalent_forms("governo sp") == ()
    assert equivalent_forms(2) == ()


def test_transformed_name_to_uf():
    assert transformed_queries("governo sao paulo") == (
        "governo sp",)
    assert transformed_queries(
        "estado mato grosso do sul") == ("estado ms",)
    assert transformed_queries(
        "secretaria rio grande do norte") == (
        "secretaria rn",)


def test_transformed_uf_to_name():
    assert transformed_queries("governo sp") == (
        "governo sao paulo",)
    assert transformed_queries("estado ms") == (
        "estado mato grosso do sul",)
    assert transformed_queries("uf df") == (
        "uf distrito federal",)


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="sp governo azul")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="governo governo",
                       body="governo registro geral")
    hits = search_brazil_state_uf_equivalence(
        index, "governo sao paulo", limit=10)
    rescued = [h for h in hits
               if h["brazil_state_uf_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "governo sp"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="sao paulo governo azul")
    hits = search_brazil_state_uf_equivalence(
        index, "governo sao paulo", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["brazil_state_uf_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("name_query", "uf_query"):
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
