"""Opt-in PT-BR morphology rescue: mechanism + pre-registered gate.

Gate frozen before first execution (docs/PT_MORPHOLOGY.md):
morph/partial Recall@10 delta >= +0.50 vs relaxed baseline on
the NEW synthetic fixture, paired sign test p < 0.01, correct
and ambiguous queries identical, nonsense stays empty,
p95 < 80 ms.  Defaults must stay byte-identical.
"""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.pt_morphology import evaluate
from aurix.pt_morphology import (
    morphology_map,
    pt_variants,
    search_pt_morphology,
)


def _index():
    idx = ContentIndex()
    idx.register("s", "a", title="navegar configuracao",
                 body="navegar configuracao segura registro")
    idx.register("s", "b", title="seguro premio",
                 body="seguro premio registro")
    idx.register("s", "c", title="solar painel",
                 body="energia solar painel rede")
    for i in range(12):
        idx.register("s", f"r{i}",
                     title="registro registro registro",
                     body="registro contexto geral")
    return idx


def test_variants_cover_pt_inflection():
    assert "navegar" in pt_variants("navegando")
    assert "configuracao" in pt_variants("configuracoes")
    assert "papel" in pt_variants("papeis")
    assert "viagem" in pt_variants("viagens")
    assert "assinar" in pt_variants("assinatura")
    assert "navegacao" in pt_variants("navegar")
    assert pt_variants("zxqw123") == ()


def test_all_oov_flexed_query_is_rescued_with_audit_trail():
    idx = _index()
    query = "navegando configurações"
    assert idx.search(query) == []  # all-OOV baseline
    hits = search_pt_morphology(idx, query)
    assert [h["id"] for h in hits] == ["a"]
    assert hits[0]["pt_morphology"] is True
    assert hits[0]["morphology_map"] == {
        "navegando": "navegar", "configuracoes": "configuracao"}
    assert hits[0]["transformed_query"] == "navegar configuracao"


def test_partial_relaxed_baseline_gets_additive_rescue_only():
    idx = _index()
    base = idx.search("registro navegando", limit=10)
    assert "a" not in {h["id"] for h in base}
    hits = search_pt_morphology(idx, "registro navegando",
                                limit=10)
    assert "a" in {h["id"] for h in hits}
    rescued = [h for h in hits if h["pt_morphology"]]
    assert [h["id"] for h in rescued] == ["a"]
    # Baseline keeps majority slots, in original relative order.
    kept = [h["id"] for h in hits if not h["pt_morphology"]]
    assert kept == [h["id"] for h in base][:len(kept)]
    assert len(kept) >= 7


def test_working_query_and_exact_lexeme_never_rewritten():
    idx = _index()
    for query in ("navegar configuracao", "seguro premio"):
        base = idx.search(query)
        hits = search_pt_morphology(idx, query)
        assert [{k: v for k, v in h.items()
                 if k not in ("pt_morphology", "morphology_map")}
                for h in hits] == base
        assert all(h["pt_morphology"] is False for h in hits)


def test_ambiguous_gender_variant_is_not_guessed():
    idx = _index()
    # "seguras" -> both "segura" (doc a) and "seguro" (doc b).
    assert morphology_map(idx, "seguras") == {}
    base = idx.search("seguras registro", limit=10)
    hits = search_pt_morphology(idx, "seguras registro", limit=10)
    assert [h["id"] for h in hits] == [h["id"] for h in base]
    assert all(h["pt_morphology"] is False for h in hits)


def test_nonsense_empty_and_default_unchanged():
    idx = _index()
    before = idx.search("navegar configuracao")
    assert search_pt_morphology(idx, "zxqwvbnm") == []
    assert search_pt_morphology(idx, "") == []
    assert idx.search("navegar configuracao") == before
    assert idx.search("navegando configuracoes") == []


def test_validation_bounds():
    idx = _index()
    with pytest.raises(ValueError):
        search_pt_morphology(idx, "navegar", limit=0)
    with pytest.raises(ValueError):
        search_pt_morphology(idx, "navegar", ranking="bogus")
    with pytest.raises(ValueError):
        search_pt_morphology(
            idx, " ".join(f"termo{i}" for i in range(21)))


def test_preregistered_gate_on_synthetic_fixture():
    result = evaluate()
    assert result["n_morph"] == 40
    assert result["baseline_morph_recall_at_10"] == 0.0
    assert result["morph_delta"] >= 0.50
    assert result["morph_sign_test_p_one_sided"] < 0.01
    assert result["morph_only_baseline"] == 0
    assert result["n_partial"] == 20
    assert result["partial_delta"] >= 0.50
    assert result["partial_only_baseline"] == 0
    assert result["correct_identical"] == result["n_correct"]
    assert result["nonsense_rescued"] == 0
    assert result["ambiguous_identical"] == result["n_ambiguous"]
    assert result["rescue_p95_ms"] < 80
