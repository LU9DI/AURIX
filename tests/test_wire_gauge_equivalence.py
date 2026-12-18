"""Wire-gauge tests (plain asserts; no pytest in the
staging VM, runner executes these directly)."""

from aurix.wire_gauge_equivalence import (
    equivalent_forms, search_wire_gauge_equivalence,
    transformed_queries)
from aurix.evaluation.wire_gauge_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_all_directions():
    forms = equivalent_forms("12 awg")
    assert forms == equivalent_forms("awg 12")
    assert forms == equivalent_forms("3,31 mm2")
    assert forms == equivalent_forms(
        "3,31 milimetros quadrados")
    assert forms == equivalent_forms("2,05 mm")
    assert forms == equivalent_forms("3.31 mm2")  # parse-only
    assert "3.31 mm2" not in forms  # never generated
    assert equivalent_forms("10 awg") == \
        equivalent_forms("5,26 mm2")
    assert equivalent_forms("18 awg") == \
        equivalent_forms("0,823 mm2")
    assert len(forms) <= 5


def test_off_table_never_snapped():
    assert equivalent_forms("2,5 mm2") == ()
    assert equivalent_forms("4 mm2") == ()
    assert equivalent_forms("6 mm2") == ()
    assert equivalent_forms("24 awg") == ()
    assert equivalent_forms("2 awg") == ()
    assert equivalent_forms("12") == ()
    assert equivalent_forms("3,31") == ()


def test_query_rewrites_keep_context():
    rewrites = transformed_queries("fio flexivel 12 awg")
    assert any(r == "fio flexivel 3,31 mm2"
               for r in rewrites)
    assert all(r.startswith("fio flexivel ")
               for r in rewrites)
    rewrites = transformed_queries("cabo 3,31 mm2")
    assert any(r == "cabo 12 awg" for r in rewrites)
    rewrites = transformed_queries("bitola 2,05 mm")
    assert any(r == "bitola 12 awg" for r in rewrites)


def test_context_is_mandatory():
    assert transformed_queries("12 awg") == ()
    assert transformed_queries("3,31 mm2") == ()
    assert transformed_queries("fio 12 awg") != ()


def test_guard_queries_all_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards_refused():
    for query in (
            "fio 12awg",                # glued, not a form
            "cateter fio 12 awg",
            "piercing fio 12 awg",
            "fio -12 awg",
            "fio 12,5 awg",
            "", "fio", 42, None):
        assert transformed_queries(query) == (), query


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="fio fio", body="registro geral")
    index.register("syn", "target", title="registro",
                   body="fio 3,31 mm2")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_wire_gauge_equivalence(
        index, "fio 12 awg", limit=10)
    rescued = [h for h in hits
               if h["wire_gauge_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"]
    assert len(rescued) <= 3  # floor(10*3/10) cap
    # Working AND query: untouched, no rescue annotation.
    hits = search_wire_gauge_equivalence(
        index, "fio 3,31 mm2", limit=10)
    assert "target" in [h["id"] for h in hits]
    assert not any(h["wire_gauge_equivalence"]
                   for h in hits)
    hits = search_wire_gauge_equivalence(
        index, "fio 3,31 mm2", limit=10,
        candidates="and")
    assert [h["id"] for h in hits] == ["target"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_wire_gauge_equivalence(
                index, "fio 12 awg", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("awg_query", "area_query",
                "diameter_query"):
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
