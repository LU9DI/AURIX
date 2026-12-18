"""Tests for card suit equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_card_suit_equivalence.py
"""

from aurix.card_suit_equivalence import (
    equivalent_query,
    search_with_card_suit_rescue,
)


def test_both_directions():
    assert equivalent_query("carta copas") == \
        "carta hearts"
    assert equivalent_query("carta hearts") == \
        "carta copas"
    assert equivalent_query("naipe ouros") == \
        "naipe diamonds"
    assert equivalent_query("naipe diamonds") == \
        "naipe ouros"
    assert equivalent_query("baralho paus") == \
        "baralho clubs"
    assert equivalent_query("baralho clubs") == \
        "baralho paus"
    assert equivalent_query("as carta espadas") == \
        "as carta spades"
    assert equivalent_query("as carta spades") == \
        "as carta espadas"
    # Singular variants -> canonical plural opposite.
    assert equivalent_query("carta copa") == \
        "carta hearts"
    assert equivalent_query("carta heart") == \
        "carta copas"
    assert equivalent_query("CARTA ESPADA") == \
        "carta spades"
    assert equivalent_query("carta pôquer ouros") == \
        "carta poquer diamonds"


def test_refusals_no_snap():
    for query in (
        "copas", "hearts",            # no mandatory context
        "carta diamante",             # off-table name
        "carta trevo",
        "carta coracao",
        "carta coringa",
        "carta copas ouros",          # two spans
        "carta copas hearts",         # PT + EN together
        "carta copas 7",              # digit rank
        "copa do mundo carta",        # guard senses
        "ouro carta anel",
        "espada carta samurai",
        "pau carta madeira",
        "tarot carta copas",
        "carta", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "carta hearts":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_card_suit_rescue(
        search, "carta copas", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["card_suit_equivalence"] is True
               for r in out)
    assert all(r["transformed_query"] == "carta hearts"
               for r in out)
    assert calls[0][1] == 10
    assert calls[1] == ("carta hearts", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_card_suit_rescue(
        search, "carta copas", 10)
    assert out is original
    assert "card_suit_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
