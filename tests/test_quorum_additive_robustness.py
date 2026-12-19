"""Additive-fill robustness: pre-registered thresholds, spent dev."""

from aurix.evaluation.quorum_additive_robustness import (
    THRESHOLD, evaluate_additive_robustness_dev)


def test_robustness_synthetic_blocked_promotion():
    data = {"data": [{"title": "T", "paragraphs": [
        {"context": "alpha beta gamma delta",
         "qas": [{"id": "q1", "question": "alpha beta gamma?",
                  "answers": [{"text": "alpha"}]}]},
        {"context": "alpha beta epsilon zeta",
         "qas": [{"id": "q2", "question": "alpha beta epsilon?",
                  "answers": [{"text": "alpha"}]}]},
    ]}]}
    out = evaluate_additive_robustness_dev(data, resamples=200)
    assert out["dev_slices"] == [2, 3]
    assert set(out["per_slice"]) == {"2", "3"}
    assert out["threshold_preregistered"] == THRESHOLD
    assert out["verdict"] in ("robust_dev_signal",
                              "fragile_dev_signal")
    assert out["promotion"] == "blocked"
    assert out["invariant_failures"] == {
        "nonfired_differs": 0, "duplicates": 0, "outside_union": 0}
    for boot in (out["bootstrap_additive_vs_baseline"],
                 out["bootstrap_additive_vs_current"]):
        assert boot["seed"] == 20261219
        assert 0.0 <= boot["p_delta_gt_0"] <= 1.0
        assert boot["ci95_net_hits"][0] <= boot["ci95_net_hits"][1]
