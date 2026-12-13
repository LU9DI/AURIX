"""Experimental score-band re-rank of slot-fill candidates (opt-in only).

Rule (PR #122, unchanged): group candidates by exact generator score,
order bands by descending score, then round-robin across bands keeping
the original order inside each band. This spreads verification across
score levels instead of exhausting the top band first.

Evidence, stated honestly (cross-repo OOS, PR #123/#124, n=4 correct
instances, AEGIS+HPSI held-out, never used for calibration): mean
correct position 43.0 -> 31.0 (-27.9%), but the pre-registered budget
gate FALHOU: verified@25 improved 0 -> 2, while verified@50 stayed
3 = 3 and verified@100 stayed 4 = 4. So the measured gain exists only
at a tight oracle budget (25); at 50+ there was no gain, and budgets
between 26 and 49 are unmeasured. That is why this is an opt-in
experimental component and the default ordering is untouched: enable
it only when the verification budget is tight, not as a general
improvement. Limit of the offline measurement: re-rank acted on the
logged prefix ending at the correct candidate, so offline positions
are an optimistic lower bound. Integrated measurement on the same
OOS pool (research/slotfill/rerank_integrated_measure.py) confirms
the gap: pool 100 gives mean position 46.75 (default 43.0), keeping
verified@25 at 2 vs 0 but dropping verified@50 to 2 vs 3; pool 300
is much worse (mean 83.25, verified@25 0). Hence the default pool is
100 and the only honest use case is a tight budget around 25 where
finding any verified candidate early matters more than mean position.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

T = TypeVar("T")

# Measured OOS evidence (PR #124); see module docstring.
EVIDENCE = {
    "n_correct_oos": 4,
    "mean_position_default": 43.0,
    "mean_position_rerank": 31.0,
    "verified_at_budget_default": {25: 0, 50: 3, 100: 4, 300: 4},
    "verified_at_budget_rerank": {25: 2, 50: 3, 100: 4, 300: 4},
    "gate_verdict": "FALHOU",  # no gain at gate budgets 50/100
    "measured_gain_budget": 25,
    "measured_no_gain_budgets": (50, 100, 300),
    "integrated_pool_100": {"mean_position": 46.75, "verified_at_25": 2,
                            "verified_at_50": 2, "verified_at_100": 4},
    "integrated_pool_300": {"mean_position": 83.25, "verified_at_25": 0,
                            "verified_at_50": 2, "verified_at_100": 2},
}


def score_band_rerank(items: Sequence[T], score: Callable[[T], float]) -> list[T]:
    """Round-robin across exact-score bands, best band first.

    Stable: original order is kept inside each band, and the result is
    a permutation of the input (nothing added, dropped, or duplicated).
    """
    bands: dict[float, list[T]] = {}
    for item in items:
        bands.setdefault(score(item), []).append(item)
    queues = [bands[s] for s in sorted(bands, reverse=True)]
    out: list[T] = []
    depth = 0
    remaining = len(items)
    while remaining:
        for queue in queues:
            if depth < len(queue):
                out.append(queue[depth])
                remaining -= 1
        depth += 1
    return out
