"""Tests for glove size equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_glove_size_equivalence.py
"""

from aurix.glove_size_equivalence import (
    equivalent_query,
    search_with_glove_size_rescue,
)


def test_both_directions():
    assert equivalent_query("luva tamanho 9") == "luva g"
    assert equivalent_query("luva 9") == "luva g"
    assert equivalent_query("LUVA TAMANHO G") == "luva 9"
    assert equivalent_query("luva gg vaqueta") == "luva 10 vaqueta"
    assert equivalent_query("par de luvas pp") == "par de luvas 6"
    assert equivalent_query("luva 11") == "luva xg"


def test_refusals_no_snap():
    for query in (
        "9", "g", "tamanho g",          # no mandatory context
        "luva 5", "luva 12",            # off-table, never snapped
        "luva egg", "luva xxg",         # off-table letter forms
        "luva pvc g", "luva boxe 9",    # pipe fitting / sport
        "luva látex g", "luva procedimento m",
        "luva goleiro 9", "luva forno g",
        "luva g gg",                    # two forms
        "luva 9 25mm",                  # leftover digits
        "luva 9,5",                     # decimal
        "luva tamanho nove",            # spelled out
        "luva", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "luva g":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_glove_size_rescue(search, "luva tamanho 9", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["glove_size_equivalence"] is True for r in out)
    assert all(r["transformed_query"] == "luva g" for r in out)
    assert calls[0][1] == 10 and calls[1] == ("luva g", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_glove_size_rescue(search, "luva 9", 10)
    assert out is original
    assert "glove_size_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
