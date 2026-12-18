"""Paper-size tests (plain asserts; no pytest in the
staging VM, runner executes these directly)."""

from aurix.paper_size_equivalence import (
    equivalent_forms, search_paper_size_equivalence,
    transformed_queries)
from aurix.evaluation.paper_size_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_all_directions():
    from_label = equivalent_forms("a4")
    assert from_label == equivalent_forms("210x297 mm")
    assert from_label == equivalent_forms("297x210")
    assert from_label == equivalent_forms("21x29,7 cm")
    assert from_label == equivalent_forms("210 297 mm")
    assert "210x297 mm" in from_label
    assert "21x29,7 cm" in from_label
    assert len(from_label) <= 9


def test_carta_letter_synonym_and_oficio():
    forms = equivalent_forms("letter")
    assert "carta" in forms and "216x279 mm" in forms
    assert equivalent_forms("ofício") == \
        equivalent_forms("216x330 mm")
    assert equivalent_forms("216x356 mm") == ()  # US Legal


def test_query_rewrites_keep_context():
    rewrites = transformed_queries("papel sulfite a4")
    assert any("210x297 mm" in r for r in rewrites)
    assert all(r.startswith("papel sulfite ")
               for r in rewrites)
    rewrites = transformed_queries("folha 21 por 29,7 cm")
    assert any(r.endswith(" a4") for r in rewrites)


def test_context_is_mandatory():
    assert transformed_queries("a4") == ()
    assert transformed_queries("210x297 mm") == ()
    assert transformed_queries("carta") == ()
    assert transformed_queries("papel a4") != ()


def test_guard_queries_all_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards_refused():
    for query in (
            "papel oficio legal",       # other-size context
            "folha 210 297",            # spaced, no unit
            "papel a4 lote 42",         # leftover number
            "papel 0x297 mm",           # zero
            "papel b5",                 # B series out of scope
            "", "papel", 42, None):
        assert transformed_queries(query) == (), query


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="papel papel", body="registro geral")
    index.register("syn", "target", title="registro",
                   body="papel 210x297 mm")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_paper_size_equivalence(
        index, "papel a4", limit=10)
    rescued = [h for h in hits
               if h["paper_size_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"]
    assert len(rescued) <= 3  # floor(10*3/10) cap
    # Working AND query: untouched, no rescue annotation.
    hits = search_paper_size_equivalence(
        index, "papel 210x297 mm", limit=10)
    assert "target" in [h["id"] for h in hits]
    assert not any(h["paper_size_equivalence"] for h in hits)
    hits = search_paper_size_equivalence(
        index, "papel 210x297 mm", limit=10,
        candidates="and")
    assert [h["id"] for h in hits] == ["target"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_paper_size_equivalence(
                index, "papel a4", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("label_query", "dims_query", "cm_query"):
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
