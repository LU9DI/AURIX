"""Criterion 4: same result set + latency bound, fail-closed gate.

Fixtures are id lists / injected timings / metric dicts only --
not a corpus and not ranking evidence. The bound (median <=
max(1.25x current median, current median + 1 ms)) was registered
before any real corpus exists; see docs/RANKING_IDF_DECISION.md.
"""

import pytest

from aurix.evaluation.corpus_loader import (
    MIN_GATE_DOCUMENTS,
    MIN_GATE_QUERIES,
    promotion_gate,
)
from aurix.evaluation.ranking import build_corpus, criterion4_report, evaluate


def test_parity_ignores_order_but_not_membership():
    report = criterion4_report(
        [["b", "a"], ["c"]], [["a", "b"], ["c"]],
        [1.0, 1.0], [1.0, 1.0])
    assert report["same_result_set"] is True
    assert report["criterion4_met"] is True

    dropped = criterion4_report(
        [["a"], ["c", "d"]], [["a", "b"], ["c"]],
        [1.0, 1.0], [1.0, 1.0])
    assert dropped["same_result_set"] is False
    assert dropped["mismatched_queries"] == 2
    assert dropped["mismatched_query_indexes"] == [0, 1]
    assert dropped["ids_only_in_candidate"] == 1
    assert dropped["ids_only_in_current"] == 1
    assert dropped["criterion4_met"] is False


def test_duplicate_hit_is_not_parity():
    report = criterion4_report([["a", "a"]], [["a", "b"]],
                               [1.0], [1.0])
    assert report["same_result_set"] is False


def test_latency_bound_ratio_and_slack():
    # Ratio binds at scale: 13 > 1.25 * 10.
    slow = criterion4_report([["a"]] * 3, [["a"]] * 3,
                             [13.0, 13.0, 13.0], [10.0, 10.0, 10.0])
    assert slow["latency_bound_ms"] == 12.5
    assert slow["latency_not_regressed"] is False
    assert slow["criterion4_met"] is False
    # Slack binds when current is sub-millisecond: 1.1 <= 0.2 + 1.
    noisy = criterion4_report([["a"]] * 3, [["a"]] * 3,
                              [1.1, 1.1, 1.1], [0.2, 0.2, 0.2])
    assert noisy["latency_bound_ms"] == 1.2
    assert noisy["latency_not_regressed"] is True
    # Exactly at the bound passes; median, not mean (outlier-safe).
    edge = criterion4_report([["a"]] * 3, [["a"]] * 3,
                             [12.5, 12.5, 999.0], [10.0, 10.0, 10.0])
    assert edge["candidate_median_ms"] == 12.5
    assert edge["latency_not_regressed"] is True


@pytest.mark.parametrize("args", [
    ([], [], [], []),
    ([["a"]], [["a"], ["b"]], [1.0], [1.0]),
    ([[1]], [["a"]], [1.0], [1.0]),
    ([["a"]], [["a"]], [float("nan")], [1.0]),
    ([["a"]], [["a"]], [-1.0], [1.0]),
    ([["a"]], [["a"]], [True], [1.0]),
    ("a", [["a"]], [1.0], [1.0]),
])
def test_malformed_inputs_refused(args):
    with pytest.raises(ValueError):
        criterion4_report(*args)


def _metrics(criterion4="absent"):
    metrics = {
        "current": {"ndcg10": 0.80, "mrr": 0.70, "top1_grade2": 30},
        "bm25": {"ndcg10": 0.83, "mrr": 0.71, "top1_grade2": 31},
        "bm25_vs_current_ndcg10": {"wins": 20, "losses": 8, "ties": 22},
    }
    if criterion4 != "absent":
        metrics["bm25_vs_current_criterion4"] = criterion4
    return metrics


def _gate(metrics):
    return promotion_gate(metrics, documents=MIN_GATE_DOCUMENTS,
                          queries=MIN_GATE_QUERIES)


def test_gate_fails_closed_without_criterion4_evidence():
    for metrics in (_metrics(), _metrics(None), _metrics({}),
                    _metrics({"same_result_set": True}),
                    _metrics({"same_result_set": "yes",
                              "latency_not_regressed": True})):
        gate = _gate(metrics)
        assert gate["gate_met"] is False
        assert gate["criteria"]["same_result_set"] is False or \
            gate["criteria"]["latency_not_regressed"] is False


def test_gate_requires_both_criterion4_halves():
    base = {"same_result_set": True, "latency_not_regressed": True}
    assert _gate(_metrics(base))["gate_met"] is True
    for broken in ({**base, "same_result_set": False},
                   {**base, "latency_not_regressed": False}):
        gate = _gate(_metrics(broken))
        assert gate["gate_met"] is False


def test_evaluate_reports_criterion4_shape():
    # Synthetic labelled corpus: shape/parity only, no claim.
    idx, queries = build_corpus(docs_per_topic=5)
    out = evaluate(idx, queries)
    for candidate in ("idf", "bm25"):
        report = out[f"{candidate}_vs_current_criterion4"]
        assert report["queries_compared"] == len(queries)
        # Same AND-search result set: only ordering may differ.
        assert report["same_result_set"] is True
        assert report["candidate_median_ms"] >= 0
        assert report["current_median_ms"] >= 0
        assert isinstance(report["latency_not_regressed"], bool)
