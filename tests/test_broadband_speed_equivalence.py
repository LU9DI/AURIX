"""Tests for broadband-speed equivalence (harness-runnable).

pytest is absent in the staging VM, so this file also runs
standalone: ``PYTHONPATH=. python3 tests/test_...py``.
"""

from aurix.broadband_speed_equivalence import (
    equivalent_forms, search_broadband_speed_equivalence,
    transformed_queries)
from aurix.evaluation.broadband_speed_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)


def test_equivalent_forms_table():
    assert equivalent_forms("500 mega") == (
        "500 mega", "500 megas", "500 mbps",
        "500 megabits")
    assert equivalent_forms("500 mbps") == (
        equivalent_forms("500 mega"))
    assert "1000 mega" in equivalent_forms("1 giga")
    assert "1 gbps" in equivalent_forms("1000 mbps")
    assert "2000 mbps" in equivalent_forms("2 giga")
    assert equivalent_forms("123 mega") == ()
    assert equivalent_forms("3 giga") == ()
    assert equivalent_forms("internet 500 mega") == ()
    assert equivalent_forms(500) == ()


def test_transformed_mega_to_mbps():
    assert "internet 500 mbps" in transformed_queries(
        "internet 500 mega")
    assert "internet 500 mega" not in transformed_queries(
        "internet 500 mega")
    assert ("fibra 300 megabits residencial"
            in transformed_queries(
                "fibra 300 megas residencial"))


def test_transformed_giga():
    out = transformed_queries("fibra 1 giga")
    assert "fibra 1000 mega" in out
    assert "fibra 1000 mbps" in out
    assert "fibra 1 gbps" in out
    assert "plano 2000 mbps" in transformed_queries(
        "plano 2 giga")


def test_guards_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query
    assert transformed_queries("500 mbps") == ()
    assert transformed_queries(None) == ()


def test_rescue_only_when_and_empty():
    index = TinyIndex()
    for i in range(30):
        index.register("syn", f"rep-{i}",
                       title="internet internet",
                       body="internet registro")
    index.register("syn", "target", title="registro",
                   body="internet 500 mbps azul")
    hits = search_broadband_speed_equivalence(
        index, "internet 500 mega", limit=10)
    rescued = [h for h in hits
               if h["broadband_speed_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"] == (
        "internet 500 mbps")
    assert len(hits) <= 10
    # Working AND query: untouched, no annotation true.
    hits = search_broadband_speed_equivalence(
        index, "internet 500 mbps", limit=10)
    baseline = index.search("internet 500 mbps", limit=10)
    assert [h["id"] for h in hits] == [
        h["id"] for h in baseline]
    assert not any(h["broadband_speed_equivalence"]
                   for h in hits)


def test_validation():
    index = TinyIndex()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_broadband_speed_equivalence(
                index, "internet 500 mega", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("mega_query", "mbps_query", "giga_query"):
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
