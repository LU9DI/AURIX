"""Opt-in PT-BR CEP equivalence; default untouched."""

from aurix.cep_equivalence import (
    equivalent_forms, search_cep_equivalence,
    transformed_queries)
from aurix.content_index import ContentIndex
from aurix.evaluation.cep_equivalence import evaluate


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="cep 01310100 endereco",
                   body="endereco registro")
    index.register("s", "b", title="20040-020 endereco",
                   body="endereco registro")
    for i in range(30):
        index.register("s", f"r{i}",
                       title="endereco endereco endereco",
                       body="endereco contexto")
    return index


def test_equivalent_forms_exact_code():
    forms = equivalent_forms("01310100")
    assert "01310 100" in forms
    assert "01310100" in forms
    assert "cep 01310100" in forms
    assert "cep 01310 100" in forms
    assert equivalent_forms("00000000") == ()
    assert equivalent_forms("11111111") == ()
    assert equivalent_forms("0131010") == ()
    assert equivalent_forms("013101000") == ()


def test_transformed_all_directions():
    assert "cep 01310100 endereco" in transformed_queries(
        "01310-100 endereco")
    assert "20040 020 endereco" in transformed_queries(
        "cep 20040020 endereco")
    assert "01310100 endereco" in transformed_queries(
        "cep 01310 100 endereco")
    assert "01310 100 endereco" in transformed_queries(
        "codigo postal: 01310-100 endereco")


def test_guards_refuse():
    for q in ("01310100 endereco",
              "01310 100 endereco",
              "00000-000 endereco",
              "cep 11111111 endereco",
              "cpf 01310100 endereco",
              "telefone 01310-100 endereco",
              "protocolo 01310100 endereco",
              "01310-1000 endereco",
              "cep 013101000 endereco",
              "pedido 01310-100 endereco",
              "cep 0131-0100 endereco",
              "endereco"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_cep_equivalence(
        _index(), "01310-100 endereco", limit=10)
    rescued = [h for h in hits if h["cep_equivalence"]]
    assert [h["id"] for h in rescued] == ["a"]
    assert rescued[0]["transformed_query"] == (
        "01310100 endereco")
    assert len(hits) <= 10


def test_working_and_query_untouched():
    index = _index()
    base = index.search("cep 01310100 endereco", limit=10)
    hits = search_cep_equivalence(
        index, "cep 01310100 endereco", limit=10)
    assert all(not h["cep_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_cep_equivalence(index, "endereco", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
