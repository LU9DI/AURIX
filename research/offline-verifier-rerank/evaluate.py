"""Offline re-ranking evaluator (protocol in PROTOCOL.md).

Pre-registered failure: FAIL (adopt=False) if re-ranked top-1 <= current
top-1, paired-bootstrap CI of the gain includes 0, verifier cost exceeds
budget, or any pool regresses. Logged candidates only; default generator
ordering is not touched.
"""

from __future__ import annotations
import random
from collections import defaultdict


def evaluate(records, *, cost_budget=None, seed=0, resamples=2000):
    # records: dicts pool, correct(bool per candidate list order), scores, cost
    if not records:
        raise ValueError("no records")
    per = defaultdict(lambda: [0, 0, 0])
    diffs = []
    for r in records:
        correct, scores = r["correct"], r["scores"]
        if len(correct) != len(scores) or not correct:
            raise ValueError("bad record")
        if any(isinstance(s, bool) or not isinstance(s, (int, float)) for s in scores):
            raise ValueError("scores must be numeric")
        cur = bool(correct[0])
        best = max(range(len(scores)), key=lambda i: scores[i])
        re = bool(correct[best])
        diffs.append(int(re) - int(cur))
        a = per[r["pool"]]
        a[0] += cur
        a[1] += re
        a[2] += 1
    n = len(diffs)
    gain = sum(diffs) / n
    rng = random.Random(seed)
    boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    ci = (boots[int(0.025 * resamples)], boots[min(resamples - 1, int(0.975 * resamples))])
    pools = {
        k: {"current": a[0] / a[2], "reranked": a[1] / a[2], "n": a[2]} for k, a in per.items()
    }
    cost_ok = cost_budget is None or all(r.get("cost", 0) <= cost_budget for r in records)
    adopt = (
        gain > 0
        and ci[0] > 0
        and cost_ok
        and all(v["reranked"] >= v["current"] for v in pools.values())
    )
    return {"n": n, "gain": gain, "ci95": ci, "pools": pools, "cost_ok": cost_ok, "adopt": adopt}
