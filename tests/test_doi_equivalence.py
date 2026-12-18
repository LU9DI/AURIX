"""Opt-in DOI equivalence; default untouched."""

from aurix.content_index import ContentIndex
from aurix.doi_equivalence import (
    equivalent_forms, search_doi_equivalence,
    transformed_queries)
from aurix.evaluation.doi_equivalence import evaluate

DOI = "10.1590/synth-1abc"


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title=f"{DOI} artigo",
                   body="artigo registro")
    # Many docs sharing prefix/context, so the relaxed
    # baseline cannot identify the target by partial match.
    for i in range(2, 40):
        index.register(
            "s", f"b{i}",
            title=f"10.1590/synth-{i}abc artigo",
            body="artigo registro")
    for i in range(20):
        index.register(
            "s", f"c{i}",
            title=(f"https://doi.org/10.1590/synth-{i}qrs "
                   "artigo"),
            body="artigo registro")
    for i in range(30):
        index.register(
            "s", f"r{i}", title="artigo artigo artigo",
            body="10 1590 synth artigo contexto")
    return index


def test_equivalent_forms_all_presentations():
    forms = equivalent_forms(DOI)
    assert "10 1590 synth 1abc" in forms
    assert "doi 10 1590 synth 1abc" in forms
    assert "https doi org 10 1590 synth 1abc" in forms
    assert "http dx doi org 10 1590 synth 1abc" in forms
    assert equivalent_forms(f"https://doi.org/{DOI}") == forms
    assert equivalent_forms(f"http://dx.doi.org/{DOI}") == forms
    assert equivalent_forms(f"doi:{DOI}") == forms
    # Percent-encoded hyphen/slash decode to the same DOI.
    assert equivalent_forms(
        "https://doi.org/10.1590/synth%2D1abc") == forms
    slash = equivalent_forms("10.1590/synth/1abc")
    assert "10 1590 synth 1abc" in slash
    assert "10 1590 synth 2f1abc" in slash
    # Case-insensitive; trailing sentence punctuation stripped.
    assert equivalent_forms("DOI:10.1590/SYNTH-1ABC.") == forms


def test_equivalent_forms_refusals():
    for bad in ("10.159/synth-1abc",          # registrant short
                "10.1590123456/synth-1abc",   # registrant long
                "11.1590/synth-1abc",         # not a DOI prefix
                "10.0000/synth-1abc",         # placeholder code
                "10.1590/example",            # placeholder suffix
                "10.1590/aaaa",               # all-same suffix
                "10.1590/synth%zz1abc",       # invalid escape
                "10.1590/synth%201abc",       # escape to space
                "10.1590/",                   # missing suffix
                "https://example.com/10.1590/synth-1abc",
                "artigo"):
        assert equivalent_forms(bad) == (), bad


def test_transformed_all_directions():
    assert "10 1590 synth 1abc artigo" in transformed_queries(
        "https://doi.org/10.1590/synth%2D1abc artigo")
    assert "10 1590 synth 1abc artigo" in transformed_queries(
        f"doi:{DOI} artigo")
    assert ("https doi org 10 1590 synth 1abc artigo"
            in transformed_queries(f"{DOI} artigo"))


def test_guards_refuse():
    for q in ("https://example.com/10.1590/synth-1abc artigo",
              f"isbn {DOI} artigo",
              f"issn {DOI} artigo",
              f"cpf {DOI} artigo",
              "doi:10.1590/example artigo",
              "doi:10.1590/synth%zz1abc artigo",
              "doi artigo",
              "doi.org/10.1590 artigo",
              "10.1590/ artigo",
              "artigo"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_doi_equivalence(
        _index(),
        "https://doi.org/10.1590/synth%2D1abc artigo",
        limit=10)
    rescued = [h for h in hits if h["doi_equivalence"]]
    assert "a" in [h["id"] for h in rescued]
    assert all(h["transformed_query"] for h in rescued)
    assert len(rescued) <= 3
    assert len(hits) <= 10


def test_working_and_query_untouched():
    index = _index()
    base = index.search(f"{DOI} artigo", limit=10)
    hits = search_doi_equivalence(index, f"{DOI} artigo",
                                  limit=10)
    assert all(not h["doi_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_doi_equivalence(index, "artigo", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
