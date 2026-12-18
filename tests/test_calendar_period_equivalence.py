"""Opt-in calendar-period equivalence; default untouched."""

from aurix.calendar_period_equivalence import (
    equivalent_forms, search_calendar_period_equivalence,
    transformed_queries)
from aurix.content_index import ContentIndex
from aurix.evaluation.calendar_period_equivalence import evaluate


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="12 meses curso",
                   body="curso registro")
    index.register("s", "b", title="15 dias ferias",
                   body="ferias registro")
    for context in ("curso", "ferias"):
        for i in range(30):
            index.register(
                "s", f"r-{context}-{i}",
                title=f"{context} {context} {context}",
                body=(f"{context} mes meses semestre semestres "
                      "ano anos dia dias quinzena quinzenas "
                      "um uma contexto"))
    return index


def test_equivalent_forms_months_family():
    forms = equivalent_forms("2 semestres")
    for expected in ("12 meses", "6 bimestres",
                     "4 trimestres", "2 semestres",
                     "1 ano"):
        assert expected in forms, expected
    assert "1 anos" not in forms
    for same in ("12 meses", "1 ano", "um ano",
                 "4 trimestres", "6 bimestres"):
        assert equivalent_forms(same) == forms, same


def test_equivalent_forms_named_periods():
    assert "3 meses" in equivalent_forms("1 trimestre")
    assert "1 trimestre" in equivalent_forms("3 meses")
    assert "um trimestre" not in equivalent_forms("3 meses")
    assert "10 anos" in equivalent_forms("1 década")
    assert "1 decada" in equivalent_forms("10 anos")
    assert "100 anos" in equivalent_forms("um século")
    assert "1200 meses" in equivalent_forms("1 seculo")
    # 7 meses is exact only as meses: no rounded period form.
    assert equivalent_forms("7 meses") == ("7 meses",)


def test_equivalent_forms_days_family_no_cross_family():
    forms = equivalent_forms("1 quinzena")
    assert forms == ("15 dias", "1 quinzena")
    assert equivalent_forms("15 dias") == forms
    assert equivalent_forms("uma quinzena") == forms
    # Months never become days and vice versa.
    assert not any("dia" in f
                   for f in equivalent_forms("1 mes"))
    assert not any("mes" in f
                   for f in equivalent_forms("30 dias"))


def test_equivalent_forms_refusals():
    for bad in ("semestre",          # no value
                "meio semestre",     # fraction not parsed
                "1,5 semestre",      # decimal
                "1.000 meses",       # thousands literal
                "06 meses",          # leading-zero code
                "0 meses",           # zero
                "uma semestre",      # gender disagreement
                "um quinzena",
                "11 seculos",        # above cap
                "244 quinzenas",     # 3660 dias, above cap
                "6meses",            # attached
                "dois semestres"):   # word value > 1
        assert equivalent_forms(bad) == (), bad
    assert equivalent_forms("10 seculos")
    assert equivalent_forms("243 quinzenas")


def test_transformed_all_directions():
    assert "12 meses curso" in transformed_queries(
        "2 semestres curso")
    assert "2 semestres curso" in transformed_queries(
        "12 meses curso")
    assert "1 quinzena ferias" in transformed_queries(
        "15 dias ferias")
    assert "15 dias ferias" in transformed_queries(
        "uma quinzena ferias")


def test_guards_refuse():
    for q in ("semestre curso",
              "meio semestre curso",
              "decada de 80 curso",
              "seculo xxi curso",
              "ano novo curso",
              "bom dia curso",
              "menos 1 semestre curso",
              "6-12 meses curso",
              "1,5 semestre curso",
              "curso"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_calendar_period_equivalence(
        _index(), "2 semestres curso", limit=10)
    rescued = [h for h in hits
               if h["calendar_period_equivalence"]]
    assert "a" in [h["id"] for h in rescued]
    assert all(h["transformed_query"] for h in rescued)
    assert len(rescued) <= 3
    assert len(hits) <= 10


def test_rescue_via_article_form():
    # No repeaters here: with uma+quinzena+ferias documents
    # present the AND set is non-empty and the working query
    # is (correctly) untouched instead of rescued.
    index = ContentIndex()
    index.register("s", "b", title="15 dias ferias",
                   body="ferias registro")
    for i in range(30):
        index.register("s", f"r-{i}",
                       title="ferias ferias ferias",
                       body="ferias dias contexto")
    hits = search_calendar_period_equivalence(
        index, "uma quinzena ferias", limit=10)
    rescued = [h for h in hits
               if h["calendar_period_equivalence"]]
    assert "b" in [h["id"] for h in rescued]


def test_working_and_query_untouched():
    index = _index()
    base = index.search("12 meses curso", limit=10)
    hits = search_calendar_period_equivalence(
        index, "12 meses curso", limit=10)
    assert all(not h["calendar_period_equivalence"]
               for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_calendar_period_equivalence(
                index, "curso", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
