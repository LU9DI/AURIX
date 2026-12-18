"""Tests for martial-arts belt colour equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_martial_belt_equivalence.py
"""

from aurix.martial_belt_equivalence import (
    equivalent_query,
    search_with_martial_belt_rescue,
)


def test_both_directions():
    assert equivalent_query("judo faixa preta") == \
        "judo black belt"
    assert equivalent_query("judo black belt") == \
        "judo faixa preta"
    assert equivalent_query("karate faixa branca") == \
        "karate white belt"
    assert equivalent_query("karate white belt") == \
        "karate faixa branca"
    assert equivalent_query("tatame faixa azul") == \
        "tatame blue belt"
    assert equivalent_query("tatame blue belt") == \
        "tatame faixa azul"
    assert equivalent_query("jiujitsu faixa roxa") == \
        "jiujitsu purple belt"
    assert equivalent_query("jiujitsu purple belt") == \
        "jiujitsu faixa roxa"
    assert equivalent_query("judo faixa marrom") == \
        "judo brown belt"
    assert equivalent_query("judo brown belt") == \
        "judo faixa marrom"
    assert equivalent_query("judô faixa vermelha") == \
        "judo red belt"
    assert equivalent_query("judo red belt") == \
        "judo faixa vermelha"
    # Declared variants -> canonical singular opposite.
    assert equivalent_query("judo faixas pretas") == \
        "judo black belt"
    assert equivalent_query("judo faixas azuis") == \
        "judo blue belt"
    assert equivalent_query("judo black belts") == \
        "judo faixa preta"
    assert equivalent_query("judo gray belt") == \
        "judo faixa cinza"
    assert equivalent_query("JUDO FAIXA AMARELA") == \
        "judo yellow belt"
    assert equivalent_query("graduação faixa verde") == \
        "graduacao green belt"


def test_refusals_no_snap():
    for query in (
        "faixa preta", "black belt",  # no mandatory context
        "judo faixa rosa",            # off-table colours
        "judo faixa coral",
        "judo faixa dourada",
        "judo pink belt",
        "judo gold belt",
        "judo faixa preta faixa azul",   # two spans
        "judo faixa preta black belt",   # PT + EN together
        "judo faixa preta 1 dan",        # digit numbering
        "judo faixa preta pedestre",     # guard senses
        "judo faixa preta salarial",
        "judo faixa preta gaza",
        "judo cinturao preto",
        "judo faixa preta tinta",
        "judo faixa preta azul",         # stray colour
        "judo faixa preta belt",         # stray belt token
        "judo", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "judo black belt":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_martial_belt_rescue(
        search, "judo faixa preta", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["martial_belt_equivalence"] is True
               for r in out)
    assert all(r["transformed_query"] == "judo black belt"
               for r in out)
    assert calls[0][1] == 10
    assert calls[1] == ("judo black belt", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_martial_belt_rescue(
        search, "judo faixa preta", 10)
    assert out is original
    assert "martial_belt_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
