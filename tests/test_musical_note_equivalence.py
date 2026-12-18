"""Musical-note tests (plain asserts; no pytest in the
staging VM, runner executes these directly)."""

from aurix.musical_note_equivalence import (
    equivalent_forms, search_musical_note_equivalence,
    transformed_queries)
from aurix.evaluation.musical_note_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_all_directions():
    forms = equivalent_forms("la4")
    assert forms == equivalent_forms("a4")
    assert forms == equivalent_forms("440 hz")
    assert forms == equivalent_forms("440 hertz")
    assert forms == equivalent_forms("midi 69")
    assert forms == equivalent_forms("440,00 hz")  # parse-only
    assert "440,00 hz" not in forms  # never generated
    assert equivalent_forms("do4") == \
        equivalent_forms("261,63 hz")
    assert equivalent_forms("do4") == \
        equivalent_forms("261.63 hz")  # parse-only
    assert "261.63 hz" not in equivalent_forms("do4")
    assert equivalent_forms("sol3") == \
        equivalent_forms("196 hz")
    assert equivalent_forms("si5") == \
        equivalent_forms("midi 83")
    assert len(forms) <= 5


def test_off_table_never_snapped():
    assert equivalent_forms("442 hz") == ()
    assert equivalent_forms("441 hz") == ()
    assert equivalent_forms("261,6 hz") == ()
    assert equivalent_forms("la2") == ()
    assert equivalent_forms("a6") == ()
    assert equivalent_forms("midi 61") == ()  # chromatic
    assert equivalent_forms("la") == ()
    assert equivalent_forms("440") == ()


def test_query_rewrites_keep_context():
    rewrites = transformed_queries("nota la4 afinacao")
    assert any(r == "nota a4 afinacao" for r in rewrites)
    assert any(r == "nota 440 hz afinacao"
               for r in rewrites)
    rewrites = transformed_queries("frequencia 440 hz")
    assert any(r == "frequencia la4" for r in rewrites)
    rewrites = transformed_queries("nota midi 60")
    assert any(r == "nota do4" for r in rewrites)


def test_context_is_mandatory():
    assert transformed_queries("la4") == ()
    assert transformed_queries("a4") == ()
    assert transformed_queries("440 hz") == ()
    assert transformed_queries("nota la4") != ()


def test_guard_queries_all_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards_refused():
    for query in (
            "nota 440hz",               # glued, not a form
            "nota midi69",              # glued, not a form
            "nota midi 69,5",
            "folha nota a4",
            "nota la4 440 hz",          # two units agreeing
            "", "nota", 42, None):
        assert transformed_queries(query) == (), query


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="nota nota", body="registro geral")
    index.register("syn", "target", title="registro",
                   body="nota a4 a4")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_musical_note_equivalence(
        index, "nota la4", limit=10)
    rescued = [h for h in hits
               if h["musical_note_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"]
    assert len(rescued) <= 3  # floor(10*3/10) cap
    # Working AND query: untouched, no rescue annotation.
    hits = search_musical_note_equivalence(
        index, "nota a4", limit=10)
    assert "target" in [h["id"] for h in hits]
    assert not any(h["musical_note_equivalence"]
                   for h in hits)
    hits = search_musical_note_equivalence(
        index, "nota a4", limit=10, candidates="and")
    assert [h["id"] for h in hits] == ["target"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_musical_note_equivalence(
                index, "nota la4", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("solfejo_query", "letter_query",
                "freq_query"):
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
