"""Additive-fill robustness on spent dev slices 2+3 (round 35).

Pre-registered in docs/QUORUM_ADDITIVE_ROBUSTNESS_DEV.md BEFORE
measuring: disjoint per-slice split, paired bootstrap, permuted
negative control, invariants, leave-one-out. Slice 4 untouched;
even a pass is spent-dev signal only, promotion stays blocked
without real consented corpus (consent_basis) + sealed qrels.
"""

from __future__ import annotations

import random
from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.quorum_shadow import in_slice_sample
from aurix.evaluation.stopword_shadow import MAX_TERMS, _unique_terms, parse_squad
from aurix.quorum_search import search_quorum

DEV_SLICES = (2, 3)
SEED = 20261219
RESAMPLES = 10000
THRESHOLD = {
    "per_slice_min_net_vs_baseline": 0,
    "bootstrap_min_p_additive_gt_baseline": 0.80,
    "bootstrap_min_p_additive_gt_current": 0.99,
    "permuted_max_net_vs_baseline": 0,
    "min_additive_minus_permuted_hits": 3,
    "loo_min_net_vs_baseline": 2,
}


def _bootstrap(deltas: list[int], rng: random.Random,
               resamples: int) -> dict[str, Any]:
    n = len(deltas)
    pos = sum(1 for d in deltas if d > 0)
    neg = sum(1 for d in deltas if d < 0)
    sums = []
    for _ in range(resamples):
        if hasattr(rng, "binomialvariate") and n:
            drawn_pos = rng.binomialvariate(n, pos / n)
            rest = n - drawn_pos
            p_neg = neg / (n - pos) if n > pos else 0.0
            drawn_neg = rng.binomialvariate(rest, p_neg) if rest else 0
            sums.append(drawn_pos - drawn_neg)
        else:
            sums.append(sum(rng.choices(deltas, k=n)) if n else 0)
    sums.sort()
    def pct(q: float) -> int:
        return sums[min(resamples - 1, max(0, int(q * resamples)))]
    return {
        "observed_net": sum(deltas),
        "discordant_pos": pos,
        "discordant_neg": neg,
        "p_delta_gt_0": sum(1 for s in sums if s > 0) / resamples,
        "ci95_net_hits": [pct(0.025), pct(0.975)],
        "resamples": resamples,
        "seed": SEED,
    }


def evaluate_additive_robustness_dev(
        data: Any, *, limit: int = 10,
        resamples: int = RESAMPLES) -> dict[str, Any]:
    """Robustness of additive fill on spent slices 2+3 only."""
    documents, questions = parse_squad(data)
    index = ContentIndex(max_entries=max(10000, len(documents)))
    for doc in documents:
        index.register("squad-dev", doc["id"], title=doc["title"],
                       body=doc["body"])
    eligible = []
    for q in questions:
        slices = [s for s in DEV_SLICES if in_slice_sample(q["id"], s)]
        if slices and len(_unique_terms(q["query"])) <= MAX_TERMS:
            eligible.append({**q, "slice": slices[0]})
    records = []
    invariant_failures = {"nonfired_differs": 0, "duplicates": 0,
                          "outside_union": 0}
    for item in eligible:
        query, gold = item["query"], item["gold"]
        baseline = [h["id"] for h in index.search(query, limit=limit)]
        current_hits = search_quorum(index, query, limit=limit)
        current = [h["id"] for h in current_hits]
        additive_hits = search_quorum(index, query, limit=limit,
                                      fill_with_baseline=True)
        additive = [h["id"] for h in additive_hits]
        fired = bool(current_hits
                     and current_hits[0]["quorum_applied"])
        keys = [(h["source"], h["id"]) for h in additive_hits]
        invariant_failures["duplicates"] += len(keys) != len(set(keys))
        invariant_failures["outside_union"] += not set(additive) <= (
            set(current) | set(baseline))
        if not fired:
            invariant_failures["nonfired_differs"] += additive != baseline
        records.append({
            "slice": item["slice"], "gold": gold, "fired": fired,
            "baseline": baseline, "current": current,
            "additive": additive,
            "fill_slots": sum(1 for h in additive_hits
                              if h.get("baseline_fill")),
        })
    def arm_stats(recs: list[dict]) -> dict[str, Any]:
        hits = {arm: sum(r["gold"] in r[arm] for r in recs)
                for arm in ("baseline", "current", "additive")}
        return {
            "eligible": len(recs),
            "fired": sum(r["fired"] for r in recs),
            "hits": hits,
            "net_additive_vs_baseline": hits["additive"] - hits["baseline"],
            "wins_additive": sum(r["gold"] in r["additive"]
                                 and r["gold"] not in r["baseline"]
                                 for r in recs),
            "regressions_additive": sum(r["gold"] in r["baseline"]
                                        and r["gold"] not in r["additive"]
                                        for r in recs),
            "regressions_current": sum(r["gold"] in r["baseline"]
                                       and r["gold"] not in r["current"]
                                       for r in recs),
        }
    per_slice = {str(s): arm_stats([r for r in records
                                    if r["slice"] == s])
                 for s in DEV_SLICES}
    overall = arm_stats(records)
    rng = random.Random(SEED)
    boot_base = _bootstrap(
        [(r["gold"] in r["additive"]) - (r["gold"] in r["baseline"])
         for r in records], rng, resamples)
    boot_current = _bootstrap(
        [(r["gold"] in r["additive"]) - (r["gold"] in r["current"])
         for r in records], rng, resamples)
    # Negative control: fill fired queries from another fired
    # query's baseline (seeded derangement), same slot count.
    fired_recs = [r for r in records if r["fired"]]
    order = list(range(len(fired_recs)))
    random.Random(SEED).shuffle(order)
    for i, j in enumerate(order):
        if i == j and len(order) > 1:
            order[i], order[(i + 1) % len(order)] = \
                order[(i + 1) % len(order)], order[i]
    permuted_hits = overall["hits"]["additive"]
    for i, rec in enumerate(fired_recs):
        donor = fired_recs[order[i]]["baseline"]
        shown = rec["current"][:limit]
        filled = list(shown)
        for doc_id in donor:
            if len(filled) >= limit:
                break
            if doc_id not in filled:
                filled.append(doc_id)
        permuted_hits += (rec["gold"] in filled) - \
            (rec["gold"] in rec["additive"])
    loo_min = min(
        (overall["net_additive_vs_baseline"]
         - ((r["gold"] in r["additive"])
            - (r["gold"] in r["baseline"])) for r in records),
        default=overall["net_additive_vs_baseline"])
    checks = {
        "per_slice_net_ok": all(
            v["net_additive_vs_baseline"]
            >= THRESHOLD["per_slice_min_net_vs_baseline"]
            and v["regressions_additive"] <= v["regressions_current"]
            for v in per_slice.values()),
        "bootstrap_vs_baseline_ok":
            boot_base["p_delta_gt_0"]
            >= THRESHOLD["bootstrap_min_p_additive_gt_baseline"],
        "bootstrap_vs_current_ok":
            boot_current["p_delta_gt_0"]
            >= THRESHOLD["bootstrap_min_p_additive_gt_current"],
        "permuted_control_ok":
            permuted_hits - overall["hits"]["baseline"]
            <= THRESHOLD["permuted_max_net_vs_baseline"]
            and overall["hits"]["additive"] - permuted_hits
            >= THRESHOLD["min_additive_minus_permuted_hits"],
        "invariants_ok": not any(invariant_failures.values()),
        "loo_ok": loo_min >= THRESHOLD["loo_min_net_vs_baseline"],
    }
    return {
        "protocol": "additive fill robustness, spent dev slices 2+3; "
                    "slice 4 untouched reserve",
        "dev_slices": list(DEV_SLICES),
        "overall": overall,
        "per_slice": per_slice,
        "bootstrap_additive_vs_baseline": boot_base,
        "bootstrap_additive_vs_current": boot_current,
        "permuted_control": {
            "hits": permuted_hits,
            "net_vs_baseline": permuted_hits - overall["hits"]["baseline"],
            "additive_minus_permuted":
                overall["hits"]["additive"] - permuted_hits,
            "seed": SEED,
        },
        "invariant_failures": invariant_failures,
        "loo_min_net_vs_baseline": loo_min,
        "threshold_preregistered": THRESHOLD,
        "checks": checks,
        "verdict": ("robust_dev_signal" if all(checks.values())
                    else "fragile_dev_signal"),
        "promotion": "blocked",
        "promotion_blockers": [
            "real consented corpus absent: no LGPD consent_basis "
            "manifest for Lucas real-use sources",
            "sealed qrels absent: no sha256_qrels_sealed",
            "slice 4 reserve not measured; dev result cannot promote",
        ],
    }
