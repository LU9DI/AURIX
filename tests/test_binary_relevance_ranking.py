"""Binary-relevance qrels (max grade 1) must not zero the gate.

A real corpus most likely arrives binary (BEIR/MS MARCO shape).
Before this slice, evaluate measured MRR/top1 at grade 2 only, so
both read exactly zero for every ranking and the promotion gate's
no-regression criteria passed vacuously. The pre-registered fix:
threshold = 2 when any grade-2 judgment exists (graded/synthetic
measurements unchanged), else 1. Fixtures here are hand-written
arithmetic checks, not a real corpus and not ranking evidence;
nothing is promoted and the default stays "current".
"""

from aurix.content_index import ContentIndex
from aurix.evaluation.corpus_loader import promotion_gate
from aurix.evaluation.ranking import evaluate, relevance_threshold


def _binary_index():
    idx = ContentIndex()
    idx.register("s", "rel", title="alfa", body="alfa beta")
    idx.register("s", "noise", title="alfa beta",
                 body=" ".join(["alfa beta"] * 20
                               + ["enchimento"] * 160))
    for i in range(20):
        idx.register("s", f"filler-{i}", title="outro tema",
                     body="conteudo diverso sem os termos buscados")
    return idx


def test_threshold_derived_from_qrels_only():
    assert relevance_threshold(
        [{"query": "q", "qrels": {"a": 1, "b": 0}}]) == 1
    assert relevance_threshold(
        [{"query": "q", "qrels": {"a": 1}},
         {"query": "r", "qrels": {"b": 2}}]) == 2


def test_binary_qrels_measure_mrr_and_top1_at_grade1():
    idx = _binary_index()
    queries = [{"query": "alfa beta",
                "qrels": {"rel": 1, "noise": 0}}]
    result = evaluate(idx, queries)
    assert result["relevance_threshold"] == 1
    # bm25 ranks the short relevant doc first (length norm);
    # current ranks the repetitive noise first, relevant second.
    assert result["bm25"]["top1_relevant"] == 1
    assert result["bm25"]["mrr"] == 1.0
    assert result["current"]["top1_relevant"] == 0
    assert result["current"]["mrr"] == 0.5
    # Grade-2 field stays honest: no grade-2 judgments exist.
    assert result["bm25"]["top1_grade2"] == 0
    # Default ordering untouched.
    assert idx.search("alfa beta") == \
        idx.search("alfa beta", ranking="current")


def _metrics(cand_top1_relevant, base_top1_relevant):
    return {
        "current": {"ndcg10": 0.80, "mrr": 0.70, "top1_grade2": 0,
                    "top1_relevant": base_top1_relevant},
        "bm25": {"ndcg10": 0.83, "mrr": 0.71, "top1_grade2": 0,
                 "top1_relevant": cand_top1_relevant},
        "bm25_vs_current_ndcg10": {"wins": 20, "losses": 8,
                                   "ties": 22},
        "bm25_vs_current_criterion4": {"same_result_set": True,
                                       "latency_not_regressed": True},
    }


def test_gate_top1_criterion_not_vacuous_on_binary_qrels():
    # Identical zero top1_grade2 must not mask a real top1
    # regression on binary qrels.
    regressing = promotion_gate(_metrics(10, 30), documents=200,
                                queries=50)
    assert regressing["top1_field"] == "top1_relevant"
    assert regressing["criteria"]["top1_not_worse_than_0.005"] \
        is False
    assert regressing["gate_met"] is False
    holding = promotion_gate(_metrics(31, 30), documents=200,
                             queries=50)
    assert holding["gate_met"] is True
    assert holding["promotion_decision"].startswith("maintainer")
