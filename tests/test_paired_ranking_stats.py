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
    for metric, aggregate in (("ndcg10", "ndcg10"), ("mrr", "mrr")):
        stats = paired[metric]
        assert stats["queries"] == len(queries)
        assert stats["wins"] + stats["losses"] + stats["ties"] == len(queries)
        assert stats["bootstrap_ci95"][0] <= stats["bootstrap_ci95"][1]
        assert 0 < stats["permutation_p"] <= 1
        # Mean paired delta matches the reported aggregate delta.
        assert stats["mean_delta"] == pytest.approx(
            report["bm25"][aggregate] - report["current"][aggregate],
            abs=2e-4)
    wins = report["bm25_vs_current_ndcg10"]
    assert (paired["ndcg10"]["wins"], paired["ndcg10"]["losses"]) == (
        wins["wins"], wins["losses"])
