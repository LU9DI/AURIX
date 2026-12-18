"""Battery-size tests (plain asserts; no pytest in the
staging VM, runner executes these directly)."""

from aurix.battery_equivalence import (
    equivalent_forms, search_battery_equivalence,
    transformed_queries)
from aurix.evaluation.battery_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_all_directions():
    from_colloquial = equivalent_forms("palito")
    assert from_colloquial == equivalent_forms("aaa")
    assert from_colloquial == equivalent_forms("lr03")
    assert from_colloquial == equivalent_forms("r03")
    assert "aaa" in from_colloquial
    assert equivalent_forms("pequena") == \
        equivalent_forms("lr6")
    assert equivalent_forms("média") == \
        equivalent_forms("c") == equivalent_forms("lr14")
    assert equivalent_forms("grande") == \
        equivalent_forms("d") == equivalent_forms("lr20")
    assert len(from_colloquial) <= 6


def test_9v_and_coin_aliases():
    forms = equivalent_forms("9 volts")
    assert forms == equivalent_forms("9v")
    assert forms == equivalent_forms("9 volt")
    assert forms == equivalent_forms("6lr61")
    assert "pp3" in forms and "mn1604" in forms
    assert equivalent_forms("cr2032") == \
        equivalent_forms("dl2032") == \
        equivalent_forms("ecr2032")
    assert equivalent_forms("lr44") == \
        equivalent_forms("ag13") == \
        equivalent_forms("a76") == \
        equivalent_forms("sr44")
    assert equivalent_forms("cr2025") == ()
    assert equivalent_forms("aaaa") == ()
    assert equivalent_forms("hr6") == ()  # NiMH, out of scope


def test_query_rewrites_keep_context():
    rewrites = transformed_queries("pilha alcalina palito")
    assert any("aaa" in r for r in rewrites)
    assert all(r.startswith("pilha alcalina ")
               for r in rewrites)
    rewrites = transformed_queries("bateria 6lr61")
    assert any(r.endswith(" 9 volts") for r in rewrites)
    rewrites = transformed_queries("pilhas aa")
    assert any(r == "pilhas pequena" for r in rewrites)


def test_context_is_mandatory():
    assert transformed_queries("palito") == ()
    assert transformed_queries("aaa") == ()
    assert transformed_queries("grande") == ()
    assert transformed_queries("pilha palito") != ()


def test_guard_queries_all_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards_refused():
    for query in (
            "pilha lr41",               # out-of-scope coin
            "bateria estacionaria grande",
            "bateria solar media",
            "pilha aa2",                # glued suffix
            "pilha palito aaa",         # agreeing pair
            "bateria notebook grande",
            "", "pilha", 42, None):
        assert transformed_queries(query) == (), query


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="pilha pilha", body="registro geral")
    index.register("syn", "target", title="lr03",
                   body="pilha lr03")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_battery_equivalence(
        index, "pilha palito", limit=10)
    rescued = [h for h in hits
               if h["battery_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"]
    assert len(rescued) <= 3  # floor(10*3/10) cap
    # Working AND query: untouched, no rescue annotation.
    hits = search_battery_equivalence(
        index, "pilha lr03", limit=10)
    assert "target" in [h["id"] for h in hits]
    assert not any(h["battery_equivalence"] for h in hits)
    hits = search_battery_equivalence(
        index, "pilha lr03", limit=10,
        candidates="and")
    assert [h["id"] for h in hits] == ["target"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_battery_equivalence(
                index, "pilha palito", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("colloquial_query", "code_query",
                "ansi_query"):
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
