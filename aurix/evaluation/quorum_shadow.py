"""Quorum fallback shadow on public judged queries (SQuAD slice 2).

Pre-registered in docs/QUORUM_SHADOW_SQUAD_SLICE2.md BEFORE this
slice was measured: SQuAD v1.1 dev (CC BY-SA 4.0, public licence
only -- no real Lucas corpus, no invented consent), reserve slice
``hash % 5 == 2`` (slices 0/1 spent by #173/#174, 3/4 untouched).
Shadow means the opt-in quorum fallback is computed next to the
default baseline and nothing is served or promoted; the default
is verified identical before/after.

Shadow gate (all required): quorum fires on >= 80 eligible,
baseline failures >= 100, paired Recall@10 delta on fired queries
>= +0.02 with bootstrap IC95 lower bound > 0 (10,000 resamples,
seed 20261218), passing regressions <= 0.5% of passing, non-fired
identical to baseline, default unchanged, p95 < 80 ms.  Passing
the shadow gate does NOT promote: promotion stays blocked until
a real consenting corpus with judged queries/qrels from Lucas
(docs/REAL_CORPUS_PROMOTION_SPEC.md) plus his explicit decision.
CI tests are offline (synthetic SQuAD-shaped fixture); only the
research runner downloads data.
"""

from __future__ import annotations

import hashlib
import math
import random
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.stopword_shadow import (
    MAX_TERMS, SAMPLE_SALT, SQUAD_DEV, _unique_terms, parse_squad)
from aurix.quorum_search import quorum_audit, search_quorum

__all__ = ["SQUAD_DEV", "evaluate_quorum_shadow",
           "in_slice_sample", "in_slice2_sample", "parse_squad"]

_BOOTSTRAP_SEED = 20261218
_BOOTSTRAP_RESAMPLES = 10_000


def in_slice_sample(query_id: str, slice_index: int) -> bool:
    if type(slice_index) is not int or not 0 <= slice_index <= 4:
        raise ValueError("slice_index must be an int in 0..4")
    digest = hashlib.sha256(
        f"{SAMPLE_SALT}:{query_id}".encode()).hexdigest()
    return int(digest[:8], 16) % 5 == slice_index


def in_slice2_sample(query_id: str) -> bool:
    """Reserve slice 2: disjoint from spent slices 0 and 1."""
    return in_slice_sample(query_id, 2)


def _bootstrap_ci95(deltas: list[int]) -> tuple[float, float]:
    if not deltas:
        return (0.0, 0.0)
    rng = random.Random(_BOOTSTRAP_SEED)
    n = len(deltas)
    means = sorted(
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(_BOOTSTRAP_RESAMPLES))
    return (means[int(0.025 * _BOOTSTRAP_RESAMPLES)],
            means[min(_BOOTSTRAP_RESAMPLES - 1,
                      int(0.975 * _BOOTSTRAP_RESAMPLES))])


def evaluate_quorum_shadow(data: Any, *, limit: int = 10,
                           slice_index: int = 2
                           ) -> dict[str, Any]:
    """Run the frozen protocol; raw paired records for fired queries."""
    documents, questions = parse_squad(data)
    index = ContentIndex(max_entries=max(10000, len(documents)))
    for doc in documents:
        index.register("squad-dev", doc["id"], title=doc["title"],
                       body=doc["body"])
    sampled = [q for q in questions
               if in_slice_sample(q["id"], slice_index)]
    eligible = [q for q in sampled
                if len(_unique_terms(q["query"])) <= MAX_TERMS]
    fired = failing = passing = 0
    failing_shadow_hits = passing_shadow_hits = 0
    passing_regressions = only_shadow = only_baseline = 0
    nonfired_total = nonfired_identical = 0
    default_unchanged = 0
    base_hits = shadow_hits = 0
    fired_deltas: list[int] = []
    fired_records: list[dict[str, Any]] = []
    latencies_ms: list[float] = []
    for item in eligible:
        query, gold = item["query"], item["gold"]
        baseline = [h["id"] for h in index.search(query, limit=limit)]
        start = time.perf_counter()
        shadow = search_quorum(index, query, limit=limit)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        shadow_ids = [h["id"] for h in shadow]
        applied = bool(shadow and shadow[0]["quorum_applied"])
        default_unchanged += [h["id"] for h in index.search(
            query, limit=limit)] == baseline
        base_hit, shadow_hit = gold in baseline, gold in shadow_ids
        base_hits += base_hit
        shadow_hits += shadow_hit
        only_shadow += shadow_hit and not base_hit
        only_baseline += base_hit and not shadow_hit
        if applied:
            fired += 1
            fired_deltas.append(int(shadow_hit) - int(base_hit))
            audit = quorum_audit(index, query)
            fired_records.append({
                "query_id": item["id"], "query": query,
                "gold": gold,
                "present_terms": audit["present_terms"],
                "quorum": audit["quorum"],
                "quorum_candidate_count":
                    audit["quorum_candidate_count"],
                "baseline_ids": baseline, "shadow_ids": shadow_ids,
                "baseline_rank": (baseline.index(gold) + 1
                                  if base_hit else None),
                "shadow_rank": (shadow_ids.index(gold) + 1
                                if shadow_hit else None),
                "delta": int(shadow_hit) - int(base_hit)})
        else:
            nonfired_total += 1
            nonfired_identical += shadow_ids == baseline
        if base_hit:
            passing += 1
            passing_shadow_hits += shadow_hit
            passing_regressions += not shadow_hit
        else:
            failing += 1
            failing_shadow_hits += shadow_hit
    n = len(eligible)
    delta_fired = (sum(fired_deltas) / len(fired_deltas)
                   if fired_deltas else None)
    ci_low, ci_high = _bootstrap_ci95(fired_deltas)
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)] \
        if latencies_ms else 0.0
    gate = {
        "fired_at_least_80": fired >= 80,
        "baseline_failures_at_least_100": failing >= 100,
        "delta_fired_at_least_0_02": bool(
            delta_fired is not None and delta_fired >= 0.02),
        "bootstrap_ci95_lower_above_0": ci_low > 0,
        "passing_regressions_at_most_0_5pct": bool(
            passing and passing_regressions <= 0.005 * passing),
        "nonfired_identical_all": nonfired_identical == nonfired_total,
        "default_unchanged_all": default_unchanged == n,
        "p95_below_80ms": p95 < 80,
    }
    return {
        "protocol": f"quorum shadow SQuAD slice {slice_index} "
                    f"(hash % 5 == {slice_index})",
        "slice_index": slice_index,
        "fired_records": fired_records,
        "documents": len(documents),
        "questions_total": len(questions),
        "sampled": len(sampled),
        "ineligible_over_20_terms": len(sampled) - n,
        "eligible": n,
        "quorum_fired": fired,
        "failing_queries": failing,
        "failing_shadow_recall_at_10": (
            failing_shadow_hits / failing if failing else None),
        "passing_queries": passing,
        "passing_shadow_recall_at_10": (
            passing_shadow_hits / passing if passing else None),
        "passing_regressions": passing_regressions,
        "overall_baseline_recall_at_10": base_hits / n if n else None,
        "overall_shadow_recall_at_10": shadow_hits / n if n else None,
        "delta_recall_at_10_fired": delta_fired,
        "delta_fired_bootstrap_ci95": [ci_low, ci_high],
        "only_shadow": only_shadow,
        "only_baseline": only_baseline,
        "nonfired_identical": nonfired_identical,
        "nonfired_total": nonfired_total,
        "default_unchanged": default_unchanged,
        "shadow_p95_ms": p95,
        "gate": gate,
        "gate_met": all(gate.values()),
        "promotion": "blocked: shadow only, default unchanged; "
                     "promotion needs Lucas's real consenting "
                     "corpus with judged queries/qrels and his "
                     "explicit decision",
    }
