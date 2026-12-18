"""Opt-in temperature equivalence; default untouched."""

from aurix.content_index import ContentIndex
from aurix.evaluation.temperature_equivalence import evaluate
from aurix.temperature_equivalence import (
    equivalent_forms, search_temperature_equivalence,
    transformed_queries)


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="25 °C forno",
                   body="forno registro")
    index.register(
        "s", "neg", title="menos 13 graus fahrenheit inverno",
        body="inverno registro")
    for context in ("forno", "inverno"):
        for i in range(30):
            index.register(
                "s", f"r-{context}-{i}",
                title=f"{context} {context} {context}",
                body=(f"{context} graus celsius fahrenheit "
                      "kelvin c f k contexto"))
    return index


def test_equivalent_forms_all_presentations():
    forms = equivalent_forms("25 °C")
    for expected in ("25 c", "25 celsius",
                     "25 graus celsius", "77 f",
                     "77 fahrenheit",
                     "77 graus fahrenheit", "298 15 k",
                     "298 15 kelvin"):
        assert expected in forms, expected
    assert "298 15 graus kelvin" not in forms
    for same in ("77 °F", "77 graus fahrenheit",
                 "298,15 K", "298.15 kelvin",
                 "25 graus celsius", "25c", "+25 °C"):
        assert equivalent_forms(same) == forms, same


def test_decimal_comma_and_trailing_zero_variant():
    forms = equivalent_forms("36,5 °C")
    assert "36 5 c" in forms
    assert "36 50 c" in forms  # 36,50 written form
    assert "97 7 f" in forms
    assert "309 65 k" in forms
    assert equivalent_forms("97,7 °F") == forms


def test_inexact_scale_generates_no_rounded_form():
    forms = equivalent_forms("100 °F")  # 37.777... °C
    assert "100 f" in forms
    assert not any(f.endswith((" c", "celsius", " k",
                               "kelvin")) for f in forms)


def test_negative_sign_preserving_only():
    forms = equivalent_forms("-40 °C")
    assert "menos 40 graus fahrenheit" in forms
    assert "menos 40 graus celsius" in forms
    assert "233 15 k" in forms
    assert "40 f" not in forms  # would match +40 °F
    assert "40 c" not in forms
    assert equivalent_forms("-40 °F") == forms
    assert equivalent_forms("menos 40 graus celsius") == forms


def test_equivalent_forms_refusals():
    for bad in ("25 graus",            # bare graus: ambiguous
                "298 graus kelvin",    # incorrect usage
                "298 k",               # k = mil ambiguity
                "-300 °C",             # below absolute zero
                "-500 °F",
                "-1 kelvin",
                "20000 °C",            # above cap
                "025 °C",              # leading-zero code
                "1.000 °C",            # thousands ambiguous
                "25,555 °C",           # 3 decimal digits
                "-0 °C",
                "25",                  # no scale
                "celsius"):            # no value
        assert equivalent_forms(bad) == (), bad
    # Absolute zero itself is valid in every scale.
    assert equivalent_forms("-273,15 °C")
    assert equivalent_forms("0 kelvin") == equivalent_forms(
        "-459,67 °F")


def test_transformed_all_directions():
    assert "25 c forno" in transformed_queries("77 °F forno")
    assert "77 f forno" in transformed_queries(
        "25 graus celsius forno")
    assert "25 c laboratorio" in transformed_queries(
        "298,15 kelvin laboratorio")
    assert ("menos 13 graus fahrenheit inverno"
            in transformed_queries("-25 °C inverno"))


def test_guards_refuse():
    for q in ("25 graus forno",
              "298 graus kelvin laboratorio",
              "298 k laboratorio",
              "-300 °C forno",
              "025 °C forno",
              "1.000 °C forno",
              "celsius forno",
              "25 graus celsius angulo",
              "40 graus celsius alcool",
              "forno"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_temperature_equivalence(
        _index(), "77 °F forno", limit=10)
    rescued = [h for h in hits
               if h["temperature_equivalence"]]
    assert "a" in [h["id"] for h in rescued]
    assert all(h["transformed_query"] for h in rescued)
    assert len(rescued) <= 3
    assert len(hits) <= 10


def test_negative_rescue_via_menos_form():
    hits = search_temperature_equivalence(
        _index(), "-25 °C inverno", limit=10)
    rescued = [h for h in hits
               if h["temperature_equivalence"]]
    assert "neg" in [h["id"] for h in rescued]


def test_working_and_query_untouched():
    index = _index()
    base = index.search("25 °C forno", limit=10)
    hits = search_temperature_equivalence(
        index, "25 °C forno", limit=10)
    assert all(not h["temperature_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_temperature_equivalence(index, "forno",
                                          **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
