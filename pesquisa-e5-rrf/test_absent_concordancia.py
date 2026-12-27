import numpy as np
from absent_concordancia import (
    FEATURES,
    build,
    fail_closed,
    metrics_at,
    percentile_norm,
    rank_features,
    rrf_scores,
)


def test_identical_rankings_max_concordance():
    f = dict(zip(FEATURES, rank_features(["a", "b", "c"], ["a", "b", "c"], "q")))
    assert f["top1_agree"] == 1 and f["jac10"] == 1 and f["rrf_stability"] == 1


def test_disjoint_rankings_zero_concordance():
    f = dict(zip(FEATURES, rank_features(["a", "b"], ["c", "d"], "q")))
    assert f["top1_agree"] == 0 and f["jac10"] == 0 and f["cross_rr_min"] == 0


def test_build_removes_relevant_and_excludes_tiny_pool():
    rows = [
        {
            "qid": "q1",
            "relevant": ["a"],
            "bm25": ["a", "b", "c", "d"],
            "e5": ["a", "c", "b", "d"],
            "absent": False,
        },
        {
            "qid": "q2",
            "relevant": ["a", "b"],
            "bm25": ["a", "b"],
            "e5": ["a", "b"],
            "absent": False,
        },
    ]
    X, XL, y, identical, pool, excluded = build(rows, {"q1": "x", "q2": "y"})
    assert len(y) == 2 and list(y) == [0, 1] and excluded == 1 and pool == [3]


def test_percentile_norm_range():
    X = percentile_norm(np.array([[1.0, 3.0], [2.0, 2.0], [3.0, 1.0]]))
    assert X.min() == 0 and X.max() == 1


def test_metrics_false_accepts():
    m = metrics_at(np.array([0.1, 0.9, 0.1, 0.9]), np.array([1, 1, 0, 0]), 0.5)
    assert m["detection"] == 0.5 and m["false_accepts"] == 1
    assert m["precision"] == 0.5


def test_fail_closed_abstains_without_agreement():
    X = np.zeros((4, len(FEATURES)))
    y = np.array([1, 1, 0, 0])
    out = fail_closed(X, y, X, y)
    assert out["detection"] == 1.0 and out["present_kept"] == 0.0
    assert out["gate_pass"] is False  # precisao 0.5 mata, mesmo detectando tudo


def test_rrf_prefers_e5_weight():
    assert rrf_scores(["a", "b"], ["b", "a"], w=0.8)[0][0] == "b"
