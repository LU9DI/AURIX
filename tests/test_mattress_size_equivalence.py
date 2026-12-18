"""Mattress-size tests (plain asserts; no pytest in the
staging VM, runner executes these directly)."""

from aurix.mattress_size_equivalence import (
    equivalent_forms, search_mattress_size_equivalence,
    transformed_queries)
from aurix.evaluation.mattress_size_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_all_directions():
    forms = equivalent_forms("casal")
    assert forms == equivalent_forms("138x188")
    assert forms == equivalent_forms("138 x 188 cm")
    assert forms == equivalent_forms("1,38x1,88 m")
    assert forms == equivalent_forms("1,38 x 1,88 metros")
    assert forms == equivalent_forms("1.38x1.88 m")
    assert "1.38x1.88 m" not in forms  # parse-only
    assert equivalent_forms("queen") == \
        equivalent_forms("queen size")  # parse-only alias
    assert "queen size" not in equivalent_forms("queen")
    assert equivalent_forms("solteiro king") == \
        equivalent_forms("96x203")
    assert equivalent_forms("solteiro king") != \
        equivalent_forms("king")
    assert equivalent_forms("berco") == \
        equivalent_forms("0,70x1,30 m")
    assert equivalent_forms("colchão viúva") == ()
    assert len(forms) <= 5


def test_off_table_never_snapped():
    assert equivalent_forms("140x190") == ()
    assert equivalent_forms("138x189") == ()
    assert equivalent_forms("188x138") == ()  # swapped
    assert equivalent_forms("138x188x25") == ()
    assert equivalent_forms("super king") == ()
    assert equivalent_forms("138") == ()
    assert equivalent_forms("1,4x1,9 m") == ()


def test_query_rewrites_keep_context():
    rewrites = transformed_queries("colchao casal molas")
    assert any(r == "colchao 138x188 molas"
               for r in rewrites)
    assert any(r == "colchao 1,38x1,88 m molas"
               for r in rewrites)
    rewrites = transformed_queries("cama 158x198")
    assert any(r == "cama queen" for r in rewrites)
    rewrites = transformed_queries("colchao 1,93x2,03 m")
    assert any(r == "colchao king" for r in rewrites)
    rewrites = transformed_queries("colchao solteiro king")
    assert any(r == "colchao 96x203" for r in rewrites)
    assert not any("193x203" in r for r in rewrites)


def test_context_is_mandatory():
    assert transformed_queries("casal") == ()
    assert transformed_queries("queen") == ()
    assert transformed_queries("138x188") == ()
    assert transformed_queries("colchao casal") != ()


def test_guard_queries_all_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards_refused():
    for query in (
            "colchao 138 x 188",        # unitless spaced
            "colchao 138x188 cm",       # stray unit token
            "colchao casal metros",     # stray unit token
            "colchao king size casal",  # two units
            "cama queen banda show",
            "", "colchao", 42, None):
        assert transformed_queries(query) == (), query


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="colchao colchao", body="registro geral")
    index.register("syn", "target", title="registro",
                   body="colchao 138x188 138x188")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_mattress_size_equivalence(
        index, "colchao casal", limit=10)
    rescued = [h for h in hits
               if h["mattress_size_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"]
    assert len(rescued) <= 3  # floor(10*3/10) cap
    # Working AND query: untouched, no rescue annotation.
    hits = search_mattress_size_equivalence(
        index, "colchao 138x188", limit=10)
    assert "target" in [h["id"] for h in hits]
    assert not any(h["mattress_size_equivalence"]
                   for h in hits)
    hits = search_mattress_size_equivalence(
        index, "colchao 138x188", limit=10,
        candidates="and")
    assert [h["id"] for h in hits] == ["target"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_mattress_size_equivalence(
                index, "colchao casal", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("name_query", "cm_query", "meters_query"):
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
