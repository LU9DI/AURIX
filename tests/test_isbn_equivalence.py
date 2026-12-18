"""Opt-in PT-BR ISBN equivalence; default untouched."""

from aurix.content_index import ContentIndex
from aurix.evaluation.isbn_equivalence import evaluate
from aurix.isbn_equivalence import (
    equivalent_forms, search_isbn_equivalence,
    transformed_queries)

# Synthetic pair, hand-computed check digits:
# core 851234567 -> ISBN-10 check 5, ISBN-13 check 3.
ISBN10 = "85-123-4567-5"
ISBN13 = "978-85-123-4567-3"


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="9788512345673 livro",
                   body="livro registro")
    index.register("s", "b", title="8512345675 livro",
                   body="livro registro")
    for i in range(30):
        index.register("s", f"r{i}",
                       title="livro livro livro",
                       body="livro contexto")
    return index


def test_equivalent_forms_conversion():
    forms = equivalent_forms(ISBN10)
    assert "9788512345673" in forms
    assert "8512345675" in forms
    assert "978 85 123 4567 3" in forms
    assert "isbn 9788512345673" in forms
    assert equivalent_forms(ISBN13) == forms
    assert equivalent_forms("9788512345673") == forms
    # 979 prefix: format variants only, no ISBN-10 form.
    forms979 = equivalent_forms("9798512345672")
    assert "9798512345672" in forms979
    assert not any(len(f) == 10 for f in forms979)
    # Wrong check digit / placeholder / short: refused.
    assert equivalent_forms("978-85-123-4567-0") == ()
    assert equivalent_forms("85-123-4567-x") == ()
    assert equivalent_forms("isbn 1111111111") == ()
    assert equivalent_forms("85-123-456") == ()


def test_transformed_all_directions():
    assert "9788512345673 livro" in transformed_queries(
        f"{ISBN10} livro")
    assert "8512345675 livro" in transformed_queries(
        f"{ISBN13} livro")
    assert "978 85 123 4567 3 livro" in transformed_queries(
        "isbn 9788512345673 livro")


def test_guards_refuse():
    for q in ("978-85-123-4567-0 livro",
              f"issn {ISBN13} livro",
              f"cpf {ISBN13} livro",
              f"doi {ISBN13} livro",
              "8512345675 livro",
              "85 1234 5675 livro",
              "isbn 85-123-456 livro",
              "isbn-10 9788512345673 livro",
              "97885123456735 livro",
              "9778512345673 livro",
              "livro"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_isbn_equivalence(
        _index(), f"{ISBN10} livro", limit=10)
    rescued = [h for h in hits if h["isbn_equivalence"]]
    assert "a" in [h["id"] for h in rescued]
    assert all(h["transformed_query"] for h in rescued)
    assert len(rescued) <= 3
    assert len(hits) <= 10


def test_working_and_query_untouched():
    index = _index()
    base = index.search("9788512345673 livro", limit=10)
    hits = search_isbn_equivalence(
        index, "9788512345673 livro", limit=10)
    assert all(not h["isbn_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_isbn_equivalence(index, "livro", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
