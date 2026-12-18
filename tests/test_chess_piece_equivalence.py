"""Tests for chess piece equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_chess_piece_equivalence.py
"""

from aurix.chess_piece_equivalence import (
    equivalent_query,
    search_with_chess_piece_rescue,
)


def test_both_directions():
    assert equivalent_query("xadrez rei") == \
        "xadrez king"
    assert equivalent_query("xadrez king") == \
        "xadrez rei"
    assert equivalent_query("xadrez rainha") == \
        "xadrez queen"
    assert equivalent_query("xadrez queen") == \
        "xadrez rainha"
    assert equivalent_query("tabuleiro torre") == \
        "tabuleiro rook"
    assert equivalent_query("tabuleiro rook") == \
        "tabuleiro torre"
    assert equivalent_query("peca bispo xadrez") == \
        "peca bishop xadrez"
    assert equivalent_query("peca bishop xadrez") == \
        "peca bispo xadrez"
    assert equivalent_query("xadrez cavalo") == \
        "xadrez knight"
    assert equivalent_query("xadrez knight") == \
        "xadrez cavalo"
    assert equivalent_query("xadrez peão") == \
        "xadrez pawn"
    assert equivalent_query("xadrez pawn") == \
        "xadrez peao"
    # Declared variants -> canonical singular opposite.
    assert equivalent_query("xadrez dama") == \
        "xadrez queen"
    assert equivalent_query("xadrez peões") == \
        "xadrez pawn"
    assert equivalent_query("xadrez knights") == \
        "xadrez cavalo"
    assert equivalent_query("XADREZ CAVALO") == \
        "xadrez knight"
    assert equivalent_query("peça torre") == \
        "peca rook"


def test_refusals_no_snap():
    for query in (
        "rei", "king",                # no mandatory context
        "xadrez castle",              # off-table name
        "xadrez elefante",
        "xadrez damas",
        "xadrez rei rainha",          # two spans
        "xadrez rei king",            # PT + EN together
        "xadrez peao e4",             # digit notation
        "rei carnaval xadrez",        # guard senses
        "rainha abelha xadrez",
        "torre predio xadrez",
        "bispo igreja xadrez",
        "cavalo fazenda xadrez",
        "peao obra xadrez",
        "xadrez", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "xadrez knight":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_chess_piece_rescue(
        search, "xadrez cavalo", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["chess_piece_equivalence"] is True
               for r in out)
    assert all(r["transformed_query"] == "xadrez knight"
               for r in out)
    assert calls[0][1] == 10
    assert calls[1] == ("xadrez knight", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_chess_piece_rescue(
        search, "xadrez cavalo", 10)
    assert out is original
    assert "chess_piece_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
