"""Paired BM25-vs-current harness stats: bootstrap CI95 + permutation p.

Arithmetic fixtures only (fixed seed, hand-checkable deltas) -- not a
corpus and not ranking evidence. Nothing here promotes BM25; the
pre-registered gate in corpus_loader is unchanged.
"""

import math

import pytest

from aurix.evaluation.retrieval_quality import paired_delta_stats


def test_identical_rankings_zero_delta_p_one():
    stats = paired_delta_stats([0.5] * 10, [0.5] * 10)
    assert stats["mean_delta"] == 0.0
    assert stats["bootstrap_ci95"] == [0.0, 0.0]
    assert stats["permutation_p"] == 1.0
    assert (stats["wins"], stats["losses"], stats["ties"]) == (0, 0, 10)


def test_constant_positive_delta_ci_collapses_and_p_is_floor():
    # Every resample mean is exactly +0.1; a sign flip reaches |mean|
    # only if all 20 signs agree, so p sits at the +1-correction floor.
    stats = paired_delta_stats([0.6] * 20, [0.5] * 20)
    assert stats["mean_delta"] == 0.1
    assert stats["bootstrap_ci95"] == [0.1, 0.1]
    assert stats["permutation_p"] == round(1 / 2001, 6)
    assert (stats["wins"], stats["losses"], stats["ties"]) == (20, 0, 0)


def test_mixed_deltas_pinned_seed_values():
    cand = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.9, 0.1, 0.8, 0.7]
    stats = paired_delta_stats(cand, [0.5] * 12)
    assert stats["mean_delta"] == 0.075
    assert stats["bootstrap_ci95"] == [-0.075, 0.208333]
    assert stats["permutation_p"] == 0.405797
    assert (stats["wins"], stats["losses"], stats["ties"]) == (7, 4, 1)
    # Positive mean, CI covering 0, p far from significant: exactly the
    # noise the sign test alone could not size.
    assert stats["bootstrap_ci95"][0] < 0 < stats["bootstrap_ci95"][1]


def test_symmetric_deltas_mean_zero_p_one_ci_covers_zero():
    stats = paired_delta_stats([0.6, 0.4] * 10, [0.5] * 20)
    assert stats["mean_delta"] == 0.0
    assert stats["permutation_p"] == 1.0
    lo, hi = stats["bootstrap_ci95"]
    assert lo < 0 < hi and lo == -hi


def test_deterministic_per_seed_and_swapping_flips_sign():
    cand = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.9, 0.1, 0.8, 0.7]
    base = [0.5] * 12
    first = paired_delta_stats(cand, base, seed=7, resamples=500)
    assert first == paired_delta_stats(cand, base, seed=7, resamples=500)
    swapped = paired_delta_stats(base, cand, seed=7, resamples=500)
    assert swapped["mean_delta"] == -first["mean_delta"]
    assert swapped["permutation_p"] == first["permutation_p"]
    assert (swapped["wins"], swapped["losses"]) == (
        first["losses"], first["wins"])


@pytest.mark.parametrize("cand,base,kwargs", [
    ([], [], {}),
    ([0.5], [0.5, 0.5], {}),
    ([True], [0.5], {}),
    ([math.nan], [0.5], {}),
    ([math.inf], [0.5], {}),
    ("0.5", [0.5], {}),
    ([0.5], [0.5], {"seed": True}),
    ([0.5], [0.5], {"resamples": 99}),
    ([0.5], [0.5], {"resamples": 20001}),
])
def test_malformed_inputs_refused(cand, base, kwargs):
    with pytest.raises(ValueError):
        paired_delta_stats(cand, base, **kwargs)


def test_evaluate_reports_paired_bm25_vs_current():
    # Synthetic fixture corpus (labelled as such in ranking.py): this
    # checks the harness wiring/shape only, not any ranking claim.
    from aurix.evaluation.ranking import build_corpus, evaluate

    index, queries = build_corpus(docs_per_topic=3)
    report = evaluate(index, queries)
    paired = report["bm25_vs_current_paired"]
    harness = paired["ndcg10"]
    assert harness["negative_controls"]["self_vs_self"]["pass"]
    assert harness["claims_ledger"][-1]["status"] == \
        "insufficient_evidence"
    for metric, aggregate in (("ndcg10", "ndcg10"), ("mrr", "mrr")):
        stats = paired[metric]["overall"] if metric == "ndcg10" \
            else paired[metric]
        assert stats["queries"] == len(queries)
        assert stats["wins"] + stats["losses"] + stats["ties"] == len(queries)
        assert stats["bootstrap_ci95"][0] <= stats["bootstrap_ci95"][1]
        assert 0 < stats["permutation_p"] <= 1
        # Mean paired delta matches the reported aggregate delta.
        assert stats["mean_delta"] == pytest.approx(
            report["bm25"][aggregate] - report["current"][aggregate],
            abs=2e-4)
    wins = report["bm25_vs_current_ndcg10"]
    overall = paired["ndcg10"]["overall"]
    assert (overall["wins"], overall["losses"]) == (
        wins["wins"], wins["losses"])


def test_holm_adjust_hand_computed():
    from aurix.evaluation.retrieval_quality import holm_adjust

    # Sorted 0.01/0.03/0.04, m=3: 3*.01=.03; max(.03, 2*.03)=.06;
    # max(.06, 1*.04)=.06. Raw-significant b/c do not survive Holm.
    assert holm_adjust({"a": 0.01, "b": 0.04, "c": 0.03}) == {
        "a": 0.03, "b": 0.06, "c": 0.06}
    assert holm_adjust({"a": 0.5, "b": 0.6}) == {"a": 1.0, "b": 1.0}
    assert holm_adjust({"only": 0.04}) == {"only": 0.04}
    for bad in ({}, {"a": -0.1}, {"a": 1.1}, {"a": True}, {"": 0.5}):
        with pytest.raises(ValueError):
            holm_adjust(bad)


def _ledger(harness):
    return {c["id"]: c["status"] for c in harness["claims_ledger"]}


def test_harness_strict_ci_bar_controls_and_ledger():
    from aurix.evaluation.retrieval_quality import paired_harness

    # Constant +0.10 delta: CI collapses to [0.1, 0.1], so the strict
    # CI95-lower >= +0.02 bar is met -- yet promotion stays
    # insufficient_evidence (no real corpus, no maintainer decision).
    harness = paired_harness([0.6] * 20, [0.5] * 20)
    assert harness["strict_evidence"]["met"] is True
    assert harness["negative_controls"]["self_vs_self"] == {
        "mean_delta": 0.0, "permutation_p": 1.0, "pass": True}
    assert harness["negative_controls"]["label_swap"]["pass"] is True
    assert _ledger(harness) == {
        "mean_delta_positive": "supported",
        "strict_ci95_lower": "supported",
        "wins_exceed_losses": "supported",
        "negative_controls": "supported",
        "promotion_justified": "insufficient_evidence",
    }
    # Constant -0.10: claims contradicted, controls still pass.
    worse = paired_harness([0.4] * 20, [0.5] * 20)
    assert worse["strict_evidence"]["met"] is False
    assert _ledger(worse)["strict_ci95_lower"] == "contradicted"
    assert _ledger(worse)["negative_controls"] == "supported"


def test_harness_strata_with_holm_and_inconclusive_ledger():
    from aurix.evaluation.retrieval_quality import paired_harness

    cand = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.9, 0.1, 0.8, 0.7]
    harness = paired_harness(cand, [0.5] * 12,
                             strata=["x"] * 6 + ["y"] * 6)
    assert harness["strata"]["x"]["mean_delta"] == 0.15
    assert harness["strata"]["x"]["holm_permutation_p"] == 0.385808
    assert harness["strata"]["y"]["holm_permutation_p"] == 1.0
    assert not harness["strata"]["x"]["holm_significant_0.05"]
    # Positive overall mean but CI covers 0 and +0.02: inconclusive,
    # not supported -- the ledger must not overclaim.
    assert _ledger(harness)["mean_delta_positive"] == "inconclusive"
    assert _ledger(harness)["strict_ci95_lower"] == "inconclusive"
    for bad_strata in (["x"], [""] * 12, "x" * 12):
        with pytest.raises(ValueError):
            paired_harness(cand, [0.5] * 12, strata=bad_strata)
    with pytest.raises(ValueError):  # 21 distinct strata > cap of 20
        paired_harness([0.5] * 21, [0.5] * 21,
                       strata=[f"s{i}" for i in range(21)])
    with pytest.raises(ValueError):
        paired_harness(cand, [0.5] * 12, strict_ci_lower=math.nan)
