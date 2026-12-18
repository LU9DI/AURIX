"""Tests for zodiac sign naming equivalence.

pytest is absent in the staging VM (declared, nothing
installed), so this file also runs as a manual harness:
    PYTHONPATH=. python3 tests/test_zodiac_sign_equivalence.py
"""

from aurix.zodiac_sign_equivalence import (
    equivalent_query,
    search_with_zodiac_sign_rescue,
)


def test_both_directions():
    assert equivalent_query("horoscopo touro") == \
        "horoscopo taurus"
    assert equivalent_query("horoscope taurus") == \
        "horoscope touro"
    assert equivalent_query("signo gemeos") == \
        "signo gemini"
    assert equivalent_query("zodiac gemini") == \
        "zodiac gemeos"
    assert equivalent_query("astral leao") == "astral leo"
    assert equivalent_query("astral leo") == "astral leao"
    assert equivalent_query("horoscopo escorpiao") == \
        "horoscopo scorpio"
    assert equivalent_query("horoscopo scorpio") == \
        "horoscopo escorpiao"
    assert equivalent_query("horoscopo sagitario") == \
        "horoscopo sagittarius"
    assert equivalent_query("horoscopo capricorn") == \
        "horoscopo capricornio"
    assert equivalent_query("horóscopo aquário") == \
        "horoscopo aquarius"
    assert equivalent_query("horoscopo pisces") == \
        "horoscopo peixes"
    assert equivalent_query("horoscopo virgem") == \
        "horoscopo virgo"
    # Declared variants -> canonical singular opposite.
    assert equivalent_query("signos touros") == \
        "signos taurus"
    assert equivalent_query("signos leoes") == "signos leo"
    assert equivalent_query("HOROSCOPO PEIXES") == \
        "horoscopo pisces"
    assert equivalent_query("ascendente gemeos") == \
        "ascendente gemini"


def test_refusals_no_snap():
    for query in (
        "touro", "taurus",          # no mandatory context
        "horoscopo aries",          # identical-token signs
        "horoscopo cancer",
        "horoscopo libra",
        "horoscopo ofiuco",         # off-table 13th sign
        "horoscope ophiuchus",
        "horoscopo touro leao",     # two signs
        "horoscopo touro taurus",   # PT + EN together
        "horoscopo touro aries",    # table + excluded
        "horoscopo touro 2026",     # digit not modelled
        "horoscopo touro fazenda",  # guard senses
        "horoscopo leao safari",
        "horoscopo peixes receita",
        "horoscopo aquario vidro",
        "horoscopo chines touro",
        "horoscopo virgem maria",
        "horoscopo", "",
    ):
        assert equivalent_query(query) is None, query


def test_rescue_only_on_empty_and_capped_annotated():
    calls = []

    def search(query, limit):
        calls.append((query, limit))
        if query == "horoscopo taurus":
            return [{"id": "d%d" % i} for i in range(10)]
        return []

    out = search_with_zodiac_sign_rescue(
        search, "horoscopo touro", 10)
    assert len(out) == 3  # floor(10*3/10)
    assert all(r["zodiac_sign_equivalence"] is True
               for r in out)
    assert all(r["transformed_query"] == "horoscopo taurus"
               for r in out)
    assert calls[0][1] == 10
    assert calls[1] == ("horoscopo taurus", 3)


def test_nonempty_and_untouched():
    original = [{"id": "x"}]

    def search(query, limit):
        return original

    out = search_with_zodiac_sign_rescue(
        search, "horoscopo touro", 10)
    assert out is original
    assert "zodiac_sign_equivalence" not in out[0]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_")]
    for test in tests:
        test()
        print("ok", test.__name__)
    print("%d/%d tests passed (manual harness, pytest absent)"
          % (len(tests), len(tests)))
