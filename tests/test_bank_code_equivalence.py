"""Tests for bank code/name equivalence.

pytest is absent in the staging VM, so this file also
runs standalone:
``PYTHONPATH=. python3 tests/test_bank_code_equivalence.py``.
"""

from aurix.bank_code_equivalence import (
    equivalent_forms,
    search_bank_code_equivalence,
    transformed_queries)
from aurix.evaluation.bank_code_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    forms = equivalent_forms("341")
    assert "itau" in forms and "itau unibanco" in forms
    assert equivalent_forms("itau") == forms
    assert equivalent_forms("itau unibanco") == forms
    assert equivalent_forms("001") == \
        ("001", "banco do brasil")
    assert equivalent_forms("banco do brasil") == \
        equivalent_forms("001")
    assert equivalent_forms("caixa economica") == \
        equivalent_forms("104")
    assert equivalent_forms("nu pagamentos") == \
        equivalent_forms("260")
    # Undeclared / short / long / non-bare: no snap.
    for bad in ("999", "238", "01", "1", "33", "0341",
                "341,0", "caixa", "nu", "banco 341",
                "banco itau"):
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms(341) == ()


def test_transformed_code_to_name():
    out = transformed_queries("banco 341")
    assert "banco itau" in out
    assert "banco 341" not in out
    out = transformed_queries("código 237")
    assert "codigo bradesco" in out
    out = transformed_queries("transferencia 001")
    assert "transferencia banco do brasil" in out
    out = transformed_queries("febraban 104")
    assert "febraban caixa economica" in out


def test_transformed_name_to_code():
    out = transformed_queries("banco itaú")
    assert "banco 341" in out
    out = transformed_queries("nubank transferencia")
    assert "260 transferencia" in out
    out = transformed_queries("banco caixa economica")
    assert "banco 104" in out
    out = transformed_queries("ted banco inter")
    assert "ted 077" in out


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries(None) == ()
    assert transformed_queries("") == ()


def test_search_rescue_and_annotation():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="itau banco lote")
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="banco banco",
                       body="banco registro geral")
    hits = search_bank_code_equivalence(
        index, "banco 341", limit=10)
    rescued = [h for h in hits
               if h["bank_code_equivalence"]]
    assert [h["id"] for h in rescued] == ["doc-1"]
    assert rescued[0]["transformed_query"] == "banco itau"
    assert len(rescued) <= 3  # floor(10*3/10) cap


def test_search_working_and_untouched():
    index = TinyIndex()
    index.register("syn", "doc-1", title="registro",
                   body="341 banco lote")
    hits = search_bank_code_equivalence(
        index, "banco 341", limit=10)
    assert [h["id"] for h in hits] == ["doc-1"]
    assert hits[0]["bank_code_equivalence"] is False
    assert hits[0]["transformed_query"] is None


def test_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("code_query", "name_query",
                "febraban_query", "alias_query"):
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
