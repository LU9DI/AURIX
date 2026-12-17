"""Opt-in multi-hop expansion: mechanism + pre-registered gate.

Gate frozen before first execution (docs/MULTIHOP_EXPANSION.md):
complete-support Recall@10 delta >= +0.08 vs relaxed single
pass on the NEW synthetic 60-case fixture, paired sign test
p < 0.01, p95 < 80 ms.  Defaults must stay byte-identical.
"""

from aurix.content_index import ContentIndex
from aurix.evaluation.multihop import evaluate
from aurix.multihop import bridge_terms, search_multihop


def _index():
    idx = ContentIndex()
    idx.register("s", "a", title="vacina campanha",
                 body="vacina campanha ponteiros saude")
    idx.register("s", "b", title="ponteiros desfecho",
                 body="ponteiros desfecho cobertura")
    idx.register("s", "c", title="solar painel",
                 body="energia solar painel rede")
    return idx


def test_second_hop_reaches_zero_query_term_document():
    idx = _index()
    assert {h["id"] for h in idx.search("vacina campanha")} == {"a"}
    hits = search_multihop(idx, "vacina campanha")
    assert {h["id"] for h in hits} >= {"a", "b"}
    hop2 = [h for h in hits if h["id"] == "b"][0]
    assert hop2["hop"] == 2
    assert "ponteiros" in hop2["bridge_terms"]


def test_bridge_terms_exclude_query_and_unique_tokens():
    idx = _index()
    hits = idx.search("vacina campanha")
    terms = bridge_terms(idx, "vacina campanha", hits)
    assert "vacina" not in terms and "campanha" not in terms
    assert "saude" not in terms  # df=1: dead end, drift source
    assert terms[0] == "ponteiros"


def test_default_search_unchanged_and_empty_stays_empty():
    idx = _index()
    before = idx.search("vacina campanha")
    search_multihop(idx, "vacina campanha")
    assert idx.search("vacina campanha") == before
    assert search_multihop(idx, "inexistente outro") == []
    assert search_multihop(idx, "") == []


def test_preregistered_gate_on_synthetic_fixture():
    result = evaluate()
    assert result["n_cases"] == 60
    # 20 cases are complete in one pass by construction; the
    # other 40 second supports share no query term.
    assert result["baseline_complete_recall_at_10"] == 20 / 60
    assert result["delta"] >= 0.08
    assert result["sign_test_p_one_sided"] < 0.01
    assert result["only_baseline"] == 0  # no complete case lost
    assert result["multihop_p95_ms"] < 80
