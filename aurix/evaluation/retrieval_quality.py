"""Measured retrieval quality: precision/recall/F1/MRR/MAP/nDCG/R-precision.

Backlog origin: README Roadmap item 5 ("persistent memory and measured
retrieval quality") and docs/ARCHITECTURE.md ("Add vector search only after
retrieval benchmarks justify its complexity and cost"). This is that
benchmark harness: any search callable returning ranked record ids can be
measured against labelled relevant sets, so a future vector/hybrid change
must beat the lexical baseline on numbers, not on assertion.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence
from typing import Any


def _validate_cases(cases: Any) -> tuple[tuple[str, frozenset[int]], ...]:
    """Snapshot labelled cases before any search runs.

    Fail-closed upfront: a malformed later case must not let earlier
    searches run, and a search mutating ``cases`` must not change what
    later cases/variants are measured on.
    """
    if isinstance(cases, (str, bytes, Mapping)) or not isinstance(cases, Sequence):
        raise ValueError("cases must contain 1-1000 labelled queries")
    if not cases or len(cases) > 1000:
        raise ValueError("cases must contain 1-1000 labelled queries")
    snapshot = []
    for case in cases:
        if not isinstance(case, Mapping):
            raise ValueError("each case must be a mapping with query/relevant")
        query, relevant = case.get("query"), case.get("relevant")
        if not isinstance(query, str) or not query.strip() or len(query) > 1000:
            raise ValueError("each case requires a non-empty query up to 1000 chars")
        if (
            not isinstance(relevant, (list, tuple, set, frozenset))
            or not relevant
            or len(relevant) > 1000
            or any(isinstance(i, bool) or not isinstance(i, int) or i < 1 for i in relevant)
            or len(set(relevant)) != len(relevant)
        ):
            raise ValueError(
                f"Case {query!r}: relevant must be 1-1000 unique positive integer ids"
            )
        snapshot.append((query, frozenset(relevant)))
    return tuple(snapshot)


def evaluate_retrieval(
    search: Callable[[str, int], Sequence[int]],
    cases: Sequence[Mapping[str, Any]],
    *,
    k: int = 5,
) -> dict[str, Any]:
    """Score ranked retrieval against labelled relevant-id sets.

    Each case: {"query": str, "relevant": [ids]}. Metrics per case and
    averaged: precision@k, recall@k, reciprocal rank of the first relevant
    hit, hit@k, F1@k, and average precision@k (mean: MAP@k). F1@k is the
    per-case harmonic mean of precision@k and recall@k (0 when no hits),
    macro-averaged over cases -- not the harmonic mean of the averaged
    precision/recall, so a case scoring 0 is not hidden by the others.
    AP@k averages
    precision at each hit rank over all relevant ids, so relevant ids
    beyond k still penalise it, unlike nDCG@k's k-capped ideal.
    R-precision is precision at depth R=len(relevant): it needs no
    arbitrary k and equals recall@R, so ``search`` may be asked for
    max(k, R) ids (R <= 1000 by case validation) while every other
    metric and the reported ``ranked`` stay capped at k; ids a search
    does not return count as non-hits. Duplicate ids in a ranking
    count once, at first rank.
    """
    if not callable(search):
        raise ValueError("search must be callable")
    if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= 100:
        raise ValueError("k must be an integer between 1 and 100")
    snapshot = _validate_cases(cases)
    per_case: list[dict[str, Any]] = []
    for query, relevant_set in snapshot:
        ranked: list[int] = []
        seen: set[int] = set()
        # Bound raw consumption: a search returning an unbounded or
        # malformed ranking must fail loudly, not hang or silently
        # score non-integer ids (e.g. True == 1) as hits.
        returned = search(query, max(k, len(relevant_set)))
        if isinstance(returned, (str, bytes)):
            raise ValueError(f"Case {query!r}: search must return integer ids")
        try:
            iterator = iter(returned)
        except TypeError:
            raise ValueError(
                f"Case {query!r}: search must return integer ids"
            ) from None
        for raw_count, record_id in enumerate(iterator, start=1):
            if raw_count > 10_000:
                raise ValueError(
                    f"Case {query!r}: search returned over 10000 ids"
                )
            if isinstance(record_id, bool) or not isinstance(record_id, int) or record_id < 1:
                raise ValueError(
                    f"Case {query!r}: search must return integer ids"
                )
            if record_id not in seen:
                seen.add(record_id)
                ranked.append(record_id)
        top = ranked[:k]
        hits = [record_id for record_id in top if record_id in relevant_set]
        precision = len(hits) / k
        recall = len(hits) / len(relevant_set)
        f1 = 2 * precision * recall / (precision + recall) if hits else 0.0
        first_rank = next(
            (rank for rank, record_id in enumerate(top, start=1)
             if record_id in relevant_set),
            None,
        )
        dcg = sum(
            1.0 / math.log2(rank + 1)
            for rank, record_id in enumerate(top, start=1)
            if record_id in relevant_set
        )
        hit_ranks = [r for r, i in enumerate(top, 1) if i in relevant_set]
        average_precision = (
            sum(n / rank for n, rank in enumerate(hit_ranks, 1)) / len(relevant_set)
        )
        r_precision = (
            sum(1 for i in ranked[: len(relevant_set)] if i in relevant_set)
            / len(relevant_set)
        )
        ideal = sum(
            1.0 / math.log2(rank + 1)
            for rank in range(1, min(k, len(relevant_set)) + 1)
        )
        per_case.append(
            {
                "query": query,
                "relevant": sorted(relevant_set),
                "ranked": top,
                "precision_at_k": precision,
                "recall_at_k": recall,
                "f1_at_k": f1,
                "reciprocal_rank": 1.0 / first_rank if first_rank else 0.0,
                "hit_at_k": bool(hits),
                "ndcg_at_k": dcg / ideal if ideal else 0.0,
                "average_precision_at_k": average_precision,
                "r_precision": r_precision,
            }
        )
    count = len(per_case)
    return {
        "k": k,
        "cases": count,
        "precision_at_k": round(sum(c["precision_at_k"] for c in per_case) / count, 4),
        "recall_at_k": round(sum(c["recall_at_k"] for c in per_case) / count, 4),
        "f1_at_k": round(sum(c["f1_at_k"] for c in per_case) / count, 4),
        "mrr": round(sum(c["reciprocal_rank"] for c in per_case) / count, 4),
        "hit_rate_at_k": round(sum(c["hit_at_k"] for c in per_case) / count, 4),
        "ndcg_at_k": round(sum(c["ndcg_at_k"] for c in per_case) / count, 4),
        "map_at_k": round(
            sum(c["average_precision_at_k"] for c in per_case) / count, 4
        ),
        "r_precision": round(sum(c["r_precision"] for c in per_case) / count, 4),
        "per_case": [
            {
                **case,
                "precision_at_k": round(case["precision_at_k"], 4),
                "recall_at_k": round(case["recall_at_k"], 4),
                "f1_at_k": round(case["f1_at_k"], 4),
                "reciprocal_rank": round(case["reciprocal_rank"], 4),
                "ndcg_at_k": round(case["ndcg_at_k"], 4),
                "average_precision_at_k": round(case["average_precision_at_k"], 4),
                "r_precision": round(case["r_precision"], 4),
            }
            for case in per_case
        ],
        "limitations": [
            "Labelled cases are only as representative as their author; "
            "small synthetic sets measure the harness, not production quality.",
        ],
    }


_METRICS = (
    "precision_at_k", "recall_at_k", "f1_at_k", "mrr", "hit_rate_at_k",
    "ndcg_at_k", "map_at_k", "r_precision",
)
# Aggregate metric -> per-case key in evaluate_retrieval reports.
_PER_CASE_KEY = {
    "mrr": "reciprocal_rank",
    "hit_rate_at_k": "hit_at_k",
    "map_at_k": "average_precision_at_k",
}


def _per_case_outcomes(report: dict, base: dict) -> dict[str, dict[str, int]]:
    """Win/loss/tie counts per metric vs baseline, case by case.

    A positive mean delta can hide regressions on most cases (one big
    win outweighing many small losses); promotion decisions need both.
    Compared on the reported (rounded) per-case values, so ties match
    what a reader sees in ``per_case``.
    """
    outcomes = {}
    for metric in _METRICS:
        key = _PER_CASE_KEY.get(metric, metric)
        wins = losses = ties = 0
        for case, base_case in zip(report["per_case"], base["per_case"], strict=True):
            diff = float(case[key]) - float(base_case[key])
            if diff > 0:
                wins += 1
            elif diff < 0:
                losses += 1
            else:
                ties += 1
        outcomes[metric] = {
            "wins": wins, "losses": losses, "ties": ties,
            "sign_test_p": _sign_test_p(wins, losses),
        }
    return outcomes


def _sign_test_p(wins: int, losses: int) -> float:
    """Two-sided exact sign-test p-value for wins vs losses (ties excluded).

    Under the null (variant == baseline) each decisive case is a fair
    coin, so p = 2 * P(X <= min(wins, losses)), X ~ Binomial(n, 1/2),
    capped at 1; no decisive case gives p = 1. Computed by recurrence
    (n <= 1000 cases) so no huge binomial coefficients are formed.
    This guards promotion decisions against reading noise as a win:
    6 wins / 4 losses is p ~= 0.75, not evidence. It is uncorrected
    for comparing several metrics/variants, and says nothing about
    effect size -- read it beside the mean delta, never instead of it.
    """
    n = wins + losses
    if n == 0:
        return 1.0
    term = 0.5 ** n  # P(X = 0); underflows to 0 only for n > ~1074
    tail = term
    for i in range(1, min(wins, losses) + 1):
        term *= (n - i + 1) / i
        tail += term
    return round(min(1.0, 2.0 * tail), 4)


def compare_rankings(
    variants: Mapping[str, Callable[[str, int], Sequence[int]]],
    cases: Sequence[Mapping[str, Any]],
    *,
    k: int = 5,
    baseline: str | None = None,
) -> dict[str, Any]:
    """Measure named ranking variants on the same labelled cases.

    Prerequisite for promoting any opt-in ranking (e.g. BM25) to default:
    variants run through the identical ``evaluate_retrieval`` harness and
    deltas are reported against ``baseline`` (first variant by default).
    This only measures; it never changes a default. A win on synthetic
    cases is not evidence for promotion -- that needs a real labelled
    corpus from the maintainer, stated in ``limitations``. Per-case
    win/loss/tie counts carry an exact two-sided sign-test p-value
    (ties excluded, uncorrected for multiple metrics) so a small
    win margin on few cases is not mistaken for evidence.
    """
    if not isinstance(variants, Mapping) or not 2 <= len(variants) <= 10:
        raise ValueError("variants must map 2-10 names to search callables")
    for name, search in variants.items():
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            raise ValueError("variant names must be non-empty strings up to 64 chars")
        if not callable(search):
            raise ValueError(f"variant {name!r}: search must be callable")
    # Snapshot (name, callable) pairs before any search runs: a variant
    # mutating the caller's mapping must not replace/delete a later
    # variant, or the comparison measures callables never validated.
    frozen_variants = tuple(variants.items())
    names = [name for name, _ in frozen_variants]
    if baseline is None:
        baseline = names[0]
    elif not isinstance(baseline, str) or baseline not in names:
        raise ValueError("baseline must name one of the variants")
    frozen = [{"query": q, "relevant": sorted(r)} for q, r in _validate_cases(cases)]
    reports = {
        name: evaluate_retrieval(search, frozen, k=k)
        for name, search in frozen_variants
    }
    base = reports[baseline]
    return {
        "k": k,
        "cases": base["cases"],
        "baseline": baseline,
        "variants": {
            name: {
                **{metric: reports[name][metric] for metric in _METRICS},
                "delta_vs_baseline": {
                    metric: round(reports[name][metric] - base[metric], 4)
                    for metric in _METRICS
                },
                "per_case_vs_baseline": _per_case_outcomes(reports[name], base),
            }
            for name in names
        },
        "limitations": [
            *base["limitations"],
            "Deltas on synthetic cases do not justify changing the default "
            "ranking; promotion requires a real labelled corpus.",
        ],
    }


def paired_delta_stats(
    candidate: Sequence[float],
    baseline: Sequence[float],
    *,
    seed: int = 20261216,
    resamples: int = 2000,
) -> dict[str, Any]:
    """Paired per-query delta: bootstrap 95% CI + permutation p-value.

    ``candidate``/``baseline`` are per-query metric values for the same
    queries in the same order (e.g. BM25 vs current nDCG@10).
    Repo anchor: docs/RANKING_IDF_DECISION.md pre-registered
    criterion 2 requires a material nDCG@10 gain, "not noise", with
    wins > losses (BM25 section: same criteria); this sizes that
    noise. Reports
    the mean delta with a percentile bootstrap CI (resampling queries
    with replacement) and a two-sided sign-flip permutation p-value
    (randomly flipping each delta's sign; p uses the +1 correction, so
    it is never 0). Both use a fixed ``seed``: same inputs, same
    numbers, on any machine. This is evidence beside the pre-registered
    promotion gate, never a gate criterion added after the fact and
    never a promotion: a CI excluding 0 on synthetic or under-sized
    data still does not justify changing the default ranking. The
    permutation null is exchangeability of the two rankings per query;
    neither statistic corrects for comparing several metrics.
    """
    for name, values in (("candidate", candidate), ("baseline", baseline)):
        if isinstance(values, (str, bytes, Mapping)) \
                or not isinstance(values, Sequence) \
                or not 1 <= len(values) <= 5000 \
                or any(isinstance(v, bool)
                       or not isinstance(v, (int, float))
                       or not math.isfinite(v) for v in values):
            raise ValueError(
                f"{name} must be 1-5000 finite per-query numbers")
    if len(candidate) != len(baseline):
        raise ValueError("candidate and baseline must pair per query")
    if type(seed) is not int or type(resamples) is not int \
            or not 100 <= resamples <= 20000:
        raise ValueError("seed must be an int, resamples 100-20000")
    deltas = [float(c) - float(b) for c, b in zip(candidate, baseline)]
    n = len(deltas)
    mean = sum(deltas) / n
    rng = random.Random(seed)
    boot = sorted(
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(resamples))
    # Nearest-rank percentiles of the bootstrap means.
    lo = boot[max(0, math.ceil(0.025 * resamples) - 1)]
    hi = boot[min(resamples - 1, math.ceil(0.975 * resamples) - 1)]
    rng = random.Random(seed + 1)
    extreme = sum(
        abs(sum(d if rng.random() < 0.5 else -d for d in deltas) / n)
        >= abs(mean) - 1e-12
        for _ in range(resamples))
    return {
        "queries": n,
        "mean_delta": round(mean, 6),
        "bootstrap_ci95": [round(lo, 6), round(hi, 6)],
        "permutation_p": round((extreme + 1) / (resamples + 1), 6),
        "wins": sum(d > 1e-9 for d in deltas),
        "losses": sum(d < -1e-9 for d in deltas),
        "ties": sum(abs(d) <= 1e-9 for d in deltas),
        "seed": seed,
        "resamples": resamples,
        "method": "paired percentile bootstrap CI95 + two-sided "
                  "sign-flip permutation (evidence only, not a "
                  "promotion gate criterion)",
    }
