"""Offline re-ranking evaluator (protocol in PROTOCOL.md).

Pre-registered failure: FAIL (adopt=False) if re-ranked top-1 <= current
top-1, paired-bootstrap CI of the gain includes 0, verifier cost exceeds
budget, or any pool regresses. Logged candidates only; default generator
ordering is not touched.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict


def evaluate(records, *, held_out_pools=None, cost_budget=None, min_gain=None, seed=None, resamples=None, top_k=None, alpha=None, min_pool_n=None):
    # Pre-registered: held-out pools declared before scoring; records from
    # undeclared pools reject, declared-but-unmeasured pools block adoption.
    if (
        not isinstance(held_out_pools, (list, tuple))
        or not held_out_pools
        or len(held_out_pools) > 1000
        or any(not isinstance(p, str) or not p.strip() or len(p) > 200 for p in held_out_pools)
        or len({p.strip() for p in held_out_pools}) != len(held_out_pools)
    ):
        raise ValueError("held_out_pools must be declared: unique non-empty strings")
    # Pool identity is the stripped name everywhere: declaring " real "
    # and logging "real" is one pool, not a missing+undeclared pair.
    declared = {p.strip() for p in held_out_pools}
    # More declared pools than records can never all be measured:
    # missing_pools would block adoption forever (declaration typo).
    if isinstance(records, (list, tuple)) and len(declared) > len(records):
        raise ValueError("held_out_pools must not exceed records")
    # records: dicts pool, correct(bool per candidate list order), scores, cost
    if not isinstance(records, (list, tuple)) or not records:
        raise ValueError("no records")
    # Pre-registered: bootstrap seed/resamples declared before scoring;
    # undeclared defaults would let the CI be re-rolled post hoc.
    # Bounded too: unbounded resamples is an evaluator DoS, and a seed
    # outside portable RNG range is not reproducible across runtimes.
    if isinstance(resamples, bool) or not isinstance(resamples, int) or not 100 <= resamples <= 100_000:
        raise ValueError("resamples must be declared: int in [100, 100000]")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**31:
        raise ValueError("seed must be declared: int in [0, 2**31)")  # noqa: TRY004
    # Pre-registered: per-candidate budget declared before scoring; an
    # undeclared budget is not an unlimited one (never adopt on cost_ok).
    if (
        isinstance(cost_budget, bool)
        or not isinstance(cost_budget, (int, float))
        or not math.isfinite(cost_budget)
        or cost_budget < 0
    ):
        raise ValueError("cost_budget must be declared: finite and >= 0")
    # Pre-registered: practical-effect floor declared before scoring; a
    # statistically positive but trivial gain is not adoptable, and an
    # undeclared floor is not zero.
    if (
        isinstance(min_gain, bool)
        or not isinstance(min_gain, (int, float))
        or not math.isfinite(min_gain)
        or not 0 <= min_gain <= 1
    ):
        # Gain is in [-1,1]; a floor above 1 is unattainable (typo, e.g.
        # percent 5 for 0.05) and would silently block every adoption.
        raise ValueError("min_gain must be declared: finite, 0 <= min_gain <= 1")
    # Pre-registered: candidate pool size top_k declared before scoring;
    # mixing/expanding k post hoc (only where the verifier wins) inflates gain.
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 2 <= top_k <= 1000:
        raise ValueError("top_k must be declared: int in [2, 1000]")  # unbounded k = evaluator DoS
    # Pre-registered: CI level alpha declared before scoring; widening
    # alpha post hoc until the CI excludes 0 is not adoption evidence.
    if (
        isinstance(alpha, bool)
        or not isinstance(alpha, (int, float))
        or not math.isfinite(alpha)
        or not 0 < alpha <= 0.5
    ):
        raise ValueError("alpha must be declared: finite, 0 < alpha <= 0.5")  # >0.5 = CI level below 50%, adoption gate too weak
    # Pre-registered: alpha/resamples must resolve both CI tails; with
    # alpha*resamples < 2 the lower quantile index is 0 (the minimum
    # bootstrap), so the declared alpha is not the alpha measured.
    if alpha * resamples < 2:
        raise ValueError("alpha/resamples must resolve CI tails: alpha*resamples >= 2")
    # Pre-registered: total bootstrap work bounded; records*resamples
    # unbounded is an evaluator DoS even with each factor capped alone.
    if len(records) * resamples > 10_000_000:
        raise ValueError("bootstrap work bound: records*resamples <= 10000000")
    # Pre-registered: candidate-scan work bounded too; records*top_k
    # unbounded is an evaluator DoS even with bootstrap work capped.
    if len(records) * top_k > 10_000_000:
        raise ValueError("scan work bound: records*top_k <= 10000000")
    # Pre-registered: minimum records per pool declared before scoring;
    # a pool measured on a handful of records cannot clear the
    # no-regression gate (undeclared floor is not 1).
    if isinstance(min_pool_n, bool) or not isinstance(min_pool_n, int) or not 1 <= min_pool_n <= len(records):
        # Above total records no pool can ever clear it (typo, e.g. a
        # percent); silently insufficient forever is not a gate.
        raise ValueError("min_pool_n must be declared: int in [1, len(records)]")
    # Every declared pool needs min_pool_n records: a declaration whose
    # product exceeds records can never clear insufficient/missing.
    if len(declared) * min_pool_n > len(records):
        raise ValueError("held_out_pools*min_pool_n must not exceed records")
    per = defaultdict(lambda: [0, 0, 0])
    diffs = []
    for r in records:
        if not isinstance(r, dict) or set(r) != {"pool", "correct", "scores", "cost"}:
            raise ValueError("record must have exactly pool/correct/scores/cost")
        correct, scores = r["correct"], r["scores"]
        if not isinstance(correct, (list, tuple)) or not isinstance(scores, (list, tuple)):
            raise ValueError("correct/scores must be candidate lists")  # noqa: TRY004
        if len(correct) != len(scores) or len(correct) != top_k:
            raise ValueError("record candidate count must equal declared top_k")
        if any(
            isinstance(s, bool) or not isinstance(s, (int, float)) or not math.isfinite(s)
            for s in scores
        ):
            raise ValueError("scores must be finite numbers")
        if any(not isinstance(c, bool) for c in correct):
            raise ValueError("correct must be booleans")
        pool = r["pool"].strip() if isinstance(r.get("pool"), str) else None
        if pool not in declared:
            raise ValueError("pool must be a declared held-out pool")
        cost = r["cost"]
        if (
            isinstance(cost, bool)
            or not isinstance(cost, (int, float))
            or not math.isfinite(cost)
            or cost < 0
        ):
            raise ValueError("cost must be finite and >= 0")
        cur = bool(correct[0])
        # Pre-registered tie rule: a tied top score earns no re-rank
        # credit (keep current); picking the correct tied candidate
        # post hoc would inflate gain.
        top = max(scores)
        winners = [i for i, s in enumerate(scores) if s == top]
        re = bool(correct[winners[0]]) if len(winners) == 1 else cur
        diffs.append(int(re) - int(cur))
        a = per[pool]
        a[0] += cur
        a[1] += re
        a[2] += 1
    n = len(diffs)
    gain = sum(diffs) / n
    rng = random.Random(seed)
    boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    ci = (boots[int(alpha / 2 * resamples)], boots[min(resamples - 1, int((1 - alpha / 2) * resamples))])
    pools = {
        k: {"current": a[0] / a[2], "reranked": a[1] / a[2], "n": a[2]} for k, a in per.items()
    }
    cost_ok = all(r["cost"] <= cost_budget for r in records)
    missing = sorted(declared - set(per))
    insufficient = sorted(k for k, v in pools.items() if v["n"] < min_pool_n)
    adopt = (
        not missing
        and not insufficient
        and gain > min_gain
        and ci[0] > 0
        and cost_ok
        and all(v["reranked"] >= v["current"] for v in pools.values())
    )
    return {
        "n": n,
        "gain": gain,
        "ci95": ci,
        "pools": pools,
        "cost_ok": cost_ok,
        "cost_budget": cost_budget,
        "min_gain": min_gain,
        "seed": seed,
        "resamples": resamples,
        "top_k": top_k,
        "alpha": alpha,
        "held_out_pools": sorted(declared),
        "missing_pools": missing,
        "min_pool_n": min_pool_n,
        "insufficient_pools": insufficient,
        "adopt": adopt,
    }
