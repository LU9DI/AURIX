"""Opt-in corpus-learned acronym expansion: mechanism + gate.

Gate frozen before first execution
(docs/ACRONYM_EXPANSION.md): acronym/expansion Recall@10
delta >= +0.50 vs relaxed baseline, paired sign test
p < 0.01 per arm, no baseline-only case,
correct/ambiguous/nonsense identical, p95 < 80 ms.
Defaults byte-identical; no external dictionary.
"""

import pytest

from aurix.acronym_expansion import (
    learned_acronyms,
    search_acronym_expansion,
    transformed_queries,
)
from aurix.content_index import ContentIndex
from aurix.evaluation.acronym_expansion import evaluate


def _index():
    idx = ContentIndex()
    idx.register(
        "s", "def-inss",
        title="Instituto Nacional do Seguro Social (INSS)",
        body="definicao registro oficial")
    idx.register("s", "target-exp",
                 title="instituto nacional do seguro social "
                       "beneficio",
                 body="beneficio registro")
    idx.register("s", "target-acr", title="INSS cadastro",
                 body="cadastro registro")
    # Ambiguous acronym: two declared expansions.
    idx.register("s", "def-rab-a", title="Rede Alfa Beta (RAB)",
                 body="definicao registro")
    idx.register("s", "def-rab-b",
                 title="Registro Anual Basico (RAB)",
                 body="definicao registro")
    idx.register("s", "target-rab",
                 title="rede alfa beta beneficio",
                 body="beneficio registro")
    for ctx in ("beneficio", "cadastro"):
        for i in range(12):
            idx.register("s", f"r-{ctx}-{i}",
                         title=f"{ctx} {ctx} {ctx}",
                         body=f"{ctx} contexto geral")
    return idx


def test_learned_only_from_corpus_and_ambiguity_omitted():
    idx = _index()
    learned = learned_acronyms(idx)
    assert learned["inss"] == ("instituto", "nacional", "do",
                               "seguro", "social")
    assert "rab" not in learned  # ambiguous: no rescue
    # Nothing is known that the corpus did not declare.
    assert "cpf" not in learned
    assert learned_acronyms(ContentIndex()) == {}


def test_acronym_query_rescued_additively():
    idx = _index()
    base = idx.search("inss beneficio", limit=10)
    assert "target-exp" not in {h["id"] for h in base}
    hits = search_acronym_expansion(idx, "inss beneficio",
                                    limit=10)
    rescued = [h for h in hits if h["acronym_expansion"]]
    assert [h["id"] for h in rescued] == ["target-exp"]
    assert rescued[0]["transformed_query"] == (
        "instituto nacional do seguro social beneficio")
    kept = [h["id"] for h in hits if not h["acronym_expansion"]]
    assert kept == [h["id"] for h in base][:len(kept)]
    assert len(kept) >= 7  # baseline keeps majority slots
    assert len(rescued) <= (10 * 3) // 10


def test_expansion_query_contracted_to_acronym():
    idx = _index()
    for query in ("instituto nacional do seguro social cadastro",
                  "instituto nacional seguro social cadastro"):
        base = idx.search(query, limit=10)
        assert "target-acr" not in {h["id"] for h in base}
        hits = search_acronym_expansion(idx, query, limit=10)
        rescued = [h["id"] for h in hits
                   if h["acronym_expansion"]]
        assert rescued == ["target-acr"]


def test_working_ambiguous_and_nonsense_untouched():
    idx = _index()
    for query in (
            "instituto nacional do seguro social beneficio",
            "inss cadastro", "rab beneficio", "zxqw beneficio"):
        base = idx.search(query, limit=10)
        hits = search_acronym_expansion(idx, query, limit=10)
        stripped = [{k: v for k, v in h.items()
                     if k not in ("acronym_expansion",
                                  "transformed_query")}
                    for h in hits]
        assert stripped == base
        assert all(h["acronym_expansion"] is False for h in hits)
    assert transformed_queries(idx, "rab beneficio") == ()


def test_reverse_definition_and_validation():
    idx = ContentIndex()
    idx.register("s", "d",
                 title="SUS (Sistema Unico de Saude)",
                 body="definicao")
    assert learned_acronyms(idx)["sus"] == (
        "sistema", "unico", "de", "saude")
    with pytest.raises(ValueError):
        search_acronym_expansion(idx, 123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        search_acronym_expansion(idx, "sus saude", limit=0)
    with pytest.raises(ValueError):
        search_acronym_expansion(idx, "sus saude",
                                 ranking="tfidf")


def test_pre_registered_synthetic_gate():
    out = evaluate()
    for arm in ("acronym", "expansion"):
        assert out[f"{arm}_delta"] >= 0.50, out
        assert out[f"{arm}_sign_test_p_one_sided"] < 0.01, out
        assert out[f"{arm}_only_baseline"] == 0, out
    assert out["correct_identical"] == out["n_correct"] == 20
    assert out["ambiguous_identical"] == out["n_ambiguous"] == 10
    assert out["nonsense_identical"] == out["n_nonsense"] == 20
    assert out["rescue_p95_ms"] < 80, out
