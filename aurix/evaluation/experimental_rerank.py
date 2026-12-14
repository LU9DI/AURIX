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
Held-out depth check (research/slotfill/rerank_depth_heldout.py, gate
committed before running, history defects n=24, pool 100 + continuation
past the pool in default order, budget 300): depth_cap=2 FALHOU --
capped-mean position 161.33 vs default 160.08, verified@25 4 vs 5,
@50 6 vs 7, @100 11 = 11, @300 16 = 16 (continuation preserves
coverage; no depth 1/2/3/uncapped beat default capped-mean). So the
cross-repo OOS gain did not replicate on this pool: maturity stays
Research Preview, opt-in only, default untouched.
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
    # depth_cap=2, pool 100, same OOS pool, gate pre-registered in
    # research/slotfill/rerank_depth_cap_measure.py: PASSOU all four
    # (@25 2>=2, @50 3>=3, mean 39.25<43.0, @100 4/4). Still n=4,
    # still opt-in; one instance got worse (70 -> 76).
    "integrated_pool_100_depth_cap_2": {
        "mean_position": 39.25, "verified_at_25": 2,
        "verified_at_50": 3, "verified_at_100": 4,
        "gate_verdict": "PASSOU"},
    # History held-out depths (gate pre-registered, n=24): FALHOU.
    # Adaptive head_cap=25+depth2, history n=24 (gate pre-registered
    # 1d6afcf): FALHOU -- mean 161.17 vs 160.08, @25 4 vs 5, @50 6 vs 7.
    # Diagnosis: depth2 wins only inside default<=25 (2W/3L), loses in
    # 26-50 and 51-100 buckets, unchanged >100 (continuation).
    "heldout_history_adaptive_head25": {
        "n": 24, "capped_mean_position": 161.17,
        "default_capped_mean_position": 160.08,
        "verified_at_25": 4, "default_verified_at_25": 5,
        "verified_at_50": 6, "default_verified_at_50": 7,
        "verified_at_100": 11, "default_verified_at_100": 11,
        "gate_verdict": "FALHOU"},
    "heldout_history_depth_2": {
        "n": 24, "capped_mean_position": 161.33,
        "default_capped_mean_position": 160.08,
        "verified_at_25": 4, "default_verified_at_25": 5,
        "verified_at_100": 11, "default_verified_at_100": 11,
        "verified_at_300": 16, "default_verified_at_300": 16,
        "gate_verdict": "FALHOU"},
}


def score_band_rerank(items: Sequence[T], score: Callable[[T], float],
                      depth_cap: int = 0, head_cap: int = 0) -> list[T]:
    """Round-robin across exact-score bands, best band first.

    Stable: original order is kept inside each band, and the result is
    a permutation of the input (nothing added, dropped, or duplicated).

    ``depth_cap`` > 0 (experimental, opt-in): only the first
    ``depth_cap`` items of each band join the round-robin head; the
    rest follow in original (default) order. Rationale, fixed before
    measuring: uncapped round-robin lets every deep low band jump the
    queue, which destroyed mean position at pool 300 (83.25) and
    verified@50 at pool 100 (2 vs default 3) in the integrated OOS
    measurement above. A cap of 2 (one probe + one follow-up per band)
    should keep the shallow-band gain at budget 25 while the tail
    returns to default order instead of being diluted. Pre-registered
    ``head_cap`` > 0 (adaptive, opt-in): truncate the round-robin head
    to ``head_cap`` positions, rest in default order. Rationale fixed
    before measuring: measured gain exists only at tight budget 25 and
    dilution past it caused the @50/@100 failures, so let re-rank
    decide only that window. Gate pre-registered in
    research/slotfill/rerank_adaptive_diagnosis.py.
    gate (research/slotfill/rerank_depth_cap_measure.py, fixed
    2026-12-13 before running): PASSOU iff on the same OOS pool,
    pool 100, depth_cap=2: verified@25 >= 2 AND verified@50 >= 3 AND
    mean correct position < 43.0 (default) AND 4/4 verified@100.
    """
    if isinstance(depth_cap, bool) or not isinstance(depth_cap, int) \
            or depth_cap < 0:
        raise ValueError("depth_cap must be a non-negative integer")
    if isinstance(head_cap, bool) or not isinstance(head_cap, int) \
            or head_cap < 0:
        raise ValueError("head_cap must be a non-negative integer")
    bands: dict[float, list[int]] = {}
    for index, item in enumerate(items):
        bands.setdefault(score(item), []).append(index)
    queues = [bands[s] for s in sorted(bands, reverse=True)]
    head_indices: list[int] = []
    depth = 0
    head = sum(len(q) if not depth_cap else min(len(q), depth_cap)
               for q in queues)
    while len(head_indices) < head:
        for queue in queues:
            limit = len(queue) if not depth_cap else min(len(queue), depth_cap)
            if depth < limit:
                head_indices.append(queue[depth])
        depth += 1
    if head_cap:
        # Adaptive depth: re-rank decides only the first ``head_cap``
        # positions (the tight verification budget); everything after
        # returns to default order, bounding dilution harm past it.
        head_indices = head_indices[:head_cap]
    if depth_cap or head_cap:
        seen = set(head_indices)
        head_indices.extend(i for i in range(len(items)) if i not in seen)
    return [items[i] for i in head_indices]
