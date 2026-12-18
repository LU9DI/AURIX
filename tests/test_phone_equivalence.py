"""Opt-in PT-BR phone equivalence; default untouched."""

from aurix.content_index import ContentIndex
from aurix.evaluation.phone_equivalence import evaluate
from aurix.phone_equivalence import (
    equivalent_forms, search_phone_equivalence,
    transformed_queries)


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="5511987654321 contato",
                   body="contato registro")
    index.register("s", "b", title="(21) 3456-7890 contato",
                   body="contato registro")
    for i in range(30):
        index.register("s", f"r{i}",
                       title="contato contato contato",
                       body="contato contexto")
    return index


def test_equivalent_forms_exact_number():
    forms = equivalent_forms("11", "987654321")
    assert "11 98765 4321" in forms
    assert "11987654321" in forms
    assert "5511987654321" in forms
    assert "11 9 8765 4321" in forms
    assert "21 3456 7890" in equivalent_forms("21", "34567890")
    assert equivalent_forms("20", "987654321") == ()
    assert equivalent_forms("11", "887654321") == ()
    assert equivalent_forms("11", "64567890") == ()


def test_transformed_all_directions():
    assert "5511987654321 contato" in transformed_queries(
        "(11) 98765-4321 contato")
    assert "11 98765 4321 contato" in transformed_queries(
        "telefone 11987654321 contato")
    assert "11 9 8765 4321 contato" in transformed_queries(
        "+55 11 98765-4321 contato")
    assert "2134567890 contato" in transformed_queries(
        "(21) 3456-7890 contato")
    assert "11 98765 4321 contato" in transformed_queries(
        "whatsapp +55 (11) 98765-4321 contato")


def test_guards_refuse():
    for q in ("11987654321 contato",
              "(20) 98765-4321 contato",
              "(11) 88765-4321 contato",
              "(11) 6456-7890 contato",
              "cpf 11987654321 contato",
              "(11) 98765-4321 ramal 123 contato",
              "0800 123 4567 contato",
              "(11) 98765 contato",
              "protocolo 11987654321 contato",
              "cep 01310100 contato",
              "(11) 98765-43210 contato",
              "+54 11 98765-4321 contato",
              "contato"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_phone_equivalence(
        _index(), "(11) 98765-4321 contato", limit=10)
    rescued = [h for h in hits if h["phone_equivalence"]]
    assert [h["id"] for h in rescued] == ["a"]
    assert rescued[0]["transformed_query"] == (
        "5511987654321 contato")
    assert len(hits) <= 10


def test_working_and_query_untouched():
    index = _index()
    base = index.search("5511987654321 contato", limit=10)
    hits = search_phone_equivalence(
        index, "5511987654321 contato", limit=10)
    assert all(not h["phone_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_phone_equivalence(index, "contato", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
