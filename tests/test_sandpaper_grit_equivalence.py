"""Tests for sandpaper grit equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_sandpaper_grit_equivalence.py
"""

from aurix.sandpaper_grit_equivalence import (
    equivalent_query,
    search_with_sandpaper_grit_rescue,
)


def test_both_directions():
    assert equivalent_query("lixa grão 120") == "lixa p120"
    assert equivalent_query("lixa 120") == "lixa p120"
    assert equivalent_query("LIXA P120") == "lixa 120"
    assert equivalent_query("lixa p 120") == "lixa 120"
    assert equivalent_query("folha abrasiva 40") == "folha abrasiva p40"
    assert equivalent_query("lixa 3000") == "lixa p3000"


def test_refusals_no_snap():
    for query in (
        "120", "p120",                 # no mandatory context
        "lixa 121", "lixa 90",         # off-table, never snapped
        "lixa 500", "lixa p16",        # off-table FEPA grades
        "lixa ansi 120", "lixa jis 120", "lixa 120 micras",
        "lixa de unha 120", "lápis grafite 120",
        "lixa p120 p220",              # two forms
        "lixa 120 230x280",            # leftover digits
        "lixa 120,5",                  # decimal
        "lixa grão cento e vinte",     # spelled out
        "lixa", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "lixa p120":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_sandpaper_grit_rescue(search, "lixa grão 120", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["sandpaper_grit_equivalence"] is True for r in out)
    assert all(r["transformed_query"] == "lixa p120" for r in out)
    assert calls[0][1] == 10 and calls[1] == ("lixa p120", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_sandpaper_grit_rescue(search, "lixa 120", 10)
    assert out is original
    assert "sandpaper_grit_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
