"""Opt-in PT-BR plate equivalence; default untouched."""

from aurix.content_index import ContentIndex
from aurix.evaluation.plate_equivalence import evaluate
from aurix.plate_equivalence import (
    equivalent_forms, search_plate_equivalence,
    transformed_queries)


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("s", "a", title="xyz1c34 veiculo",
                   body="veiculo registro")
    index.register("s", "b", title="qrs-5678 veiculo",
                   body="veiculo registro")
    for i in range(30):
        index.register("s", f"r{i}",
                       title="veiculo veiculo veiculo",
                       body="veiculo contexto")
    return index


def test_equivalent_forms_conversion():
    forms = equivalent_forms("XYZ-1234")
    assert "xyz1234" in forms
    assert "xyz 1234" in forms
    assert "xyz1c34" in forms  # second digit 2 -> C
    assert "placa xyz1c34" in forms
    assert equivalent_forms("xyz1c34") == forms
    # K-Z Mercosul: no legacy equivalent generated.
    kz = equivalent_forms("xyz1k34")
    assert "xyz1k34" in kz
    assert not any(f[3:].isdigit() for f in kz
                   if len(f) == 7)
    assert equivalent_forms("abc1234") == ()
    assert equivalent_forms("aaa0000") == ()
    assert equivalent_forms("xyz123") == ()


def test_transformed_all_directions():
    assert "xyz1c34 veiculo" in transformed_queries(
        "xyz-1234 veiculo")
    assert "qrs 5678 veiculo" in transformed_queries(
        "qrs5g78 veiculo")  # 6 -> G
    assert "xyz1c34 veiculo" in transformed_queries(
        "placa xyz 1234 veiculo")


def test_guards_refuse():
    for q in ("abc1234 veiculo", "abc1c34 veiculo",
              "aaa0000 veiculo", "cpf xyz1234 veiculo",
              "chassi xyz1c34 veiculo",
              "renavam xyz1234 veiculo",
              "cep xyz1234 veiculo", "xyz12345 veiculo",
              "xyz12d4 veiculo", "xyz-12345 veiculo",
              "xy1234 veiculo", "veiculo"):
        assert transformed_queries(q) == (), q


def test_rescue_annotated_and_capped():
    hits = search_plate_equivalence(
        _index(), "xyz-1234 veiculo", limit=10)
    rescued = [h for h in hits if h["plate_equivalence"]]
    assert [h["id"] for h in rescued] == ["a"]
    assert rescued[0]["transformed_query"] == (
        "xyz1c34 veiculo")
    assert len(hits) <= 10


def test_working_and_query_untouched():
    index = _index()
    base = index.search("xyz1c34 veiculo", limit=10)
    hits = search_plate_equivalence(
        index, "xyz1c34 veiculo", limit=10)
    assert all(not h["plate_equivalence"] for h in hits)
    assert [h["id"] for h in hits] == [h["id"] for h in base]


def test_validation():
    index = _index()
    for bad in ({"limit": 0}, {"ranking": "x"},
                {"candidates": "x"}):
        try:
            search_plate_equivalence(index, "veiculo", **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_synthetic_gate_passes():
    result = evaluate()
    assert result["gate_pass"], result
