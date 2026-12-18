"""Tests for photo print size equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_photo_print_size_equivalence.py
"""

from aurix.photo_print_size_equivalence import (
    equivalent_query,
    search_with_photo_print_size_rescue,
)


def test_both_directions():
    assert equivalent_query("foto 10x15") == "foto 4x6"
    assert equivalent_query("foto 10 x 15 cm") == "foto 4x6"
    assert equivalent_query("FOTO 4X6") == "foto 10x15"
    assert equivalent_query("foto 4 x 6 polegadas") == "foto 10x15"
    assert equivalent_query("moldura 20x30cm") == "moldura 8x12"
    assert equivalent_query("revelação foto 12x18") == \
        "revelacao foto 30x45"


def test_refusals_no_snap():
    for query in (
        "10x15", "4x6",                  # no mandatory context
        "foto 9x12", "foto 11x15",       # off-table, never snapped
        "foto 3x5", "foto 10x20",
        "foto 15x10", "foto 6x4",        # reversed: orientation
        "foto 10x15 polegadas",          # unit contradicts side
        "foto 4x6 cm",
        "foto 10x15 13x18",              # two pairs
        "foto 10x15 20 unidades",        # leftover digits
        "foto 10,5x15",                  # decimal
        "foto dez por quinze",           # spelled out
        "tela foto 20x30", "foto a4 10x15",  # guard senses
        "moldura janela 20x30",
        "foto", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "foto 4x6":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_photo_print_size_rescue(search, "foto 10x15", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["photo_print_size_equivalence"] is True for r in out)
    assert all(r["transformed_query"] == "foto 4x6" for r in out)
    assert calls[0][1] == 10 and calls[1] == ("foto 4x6", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_photo_print_size_rescue(search, "foto 10x15", 10)
    assert out is original
    assert "photo_print_size_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
