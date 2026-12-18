"""Tests for steak doneness equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_steak_doneness_equivalence.py
"""

from aurix.steak_doneness_equivalence import (
    equivalent_query,
    search_with_steak_doneness_rescue,
)


def test_both_directions():
    assert equivalent_query("carne mal passado") == \
        "carne rare"
    assert equivalent_query("carne rare") == \
        "carne mal passado"
    assert equivalent_query(
        "bife ao ponto para mal passado") == \
        "bife medium rare"
    assert equivalent_query("bife medium rare") == \
        "bife ao ponto para mal passado"
    assert equivalent_query("picanha ao ponto") == \
        "picanha medium"
    assert equivalent_query("picanha medium") == \
        "picanha ao ponto"
    assert equivalent_query(
        "carne ao ponto para bem") == "carne medium well"
    assert equivalent_query("carne medium well") == \
        "carne ao ponto para bem passado"
    assert equivalent_query("bife bem passada") == \
        "bife well done"
    assert equivalent_query("bife well-done") == \
        "bife bem passado"
    assert equivalent_query("CARNE MAL PASSADA") == \
        "carne rare"
    assert equivalent_query("filé ao ponto") == \
        "file medium"


def test_refusals_no_snap():
    for query in (
        "mal passado", "rare",        # no mandatory context
        "carne selada",               # off-table grade
        "carne bleu",
        "carne ao ponto menos",       # off-table variant
        "carne ao ponto mais",
        "carne quase bem passado",
        "frango mal passado",         # guard proteins
        "peixe ao ponto",
        "ovo bem passado",
        "carne mal passado bem passado",  # two spans
        "carne rare mal passado",     # PT + EN together
        "carne medium rare well done",
        "carne ao ponto mal passado",  # ambiguous, no para
        "carne mal passado 54 graus",  # digit/temperature
        "ponto de onibus carne",      # guard sense
        "carne", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "carne rare":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_steak_doneness_rescue(
        search, "carne mal passado", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["steak_doneness_equivalence"] is True
               for r in out)
    assert all(r["transformed_query"] == "carne rare"
               for r in out)
    assert calls[0][1] == 10
    assert calls[1] == ("carne rare", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_steak_doneness_rescue(
        search, "carne mal passado", 10)
    assert out is original
    assert "steak_doneness_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
