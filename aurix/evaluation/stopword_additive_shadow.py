"""AZTI-20 reserve-slice shadow proof of the additive rescue.

Pre-registered in docs/STOPWORD_ADDITIVE_AZTI20.md BEFORE this
slice was measured: SQuAD v1.1 dev (CC BY-SA 4.0, public licence
only), the disjoint reserve slice ``hash % 5 == 1`` (~20% of the
questions; slice 0 was spent by #173 and is untouched here,
slices 2/3/4 stay in reserve).  Shadow means the opt-in additive
rescue is computed next to the default baseline and nothing is
served or promoted; the default is verified identical
before/after.

Gate (all required): rescue fires on >= 30 eligible queries,
shadow Recall@10 on baseline-failing queries > 0, one-sided
paired sign test p < 0.01, ZERO regressions on baseline-passing
queries, non-rescue queries identical to baseline, default
unchanged.  Failing the gate is recorded as negative evidence;
no tuning and no re-run on this slice.  CI tests are offline
(synthetic SQuAD-shaped fixture); only the research runner
downloads data.
"""

from __future__ import annotations

import hashlib
import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.stopword_shadow import (
    MAX_TERMS, SAMPLE_SALT, SQUAD_DEV, _unique_terms, parse_squad)
from aurix.stopword_additive import search_stopwords_additive

__all__ = ["SQUAD_DEV", "evaluate_additive_shadow",
           "in_reserve_sample", "parse_squad"]


def in_reserve_sample(query_id: str) -> bool:
    """AZTI-20 reserve slice 1: disjoint from spent slice 0."""
    digest = hashlib.sha256(
        f"{SAMPLE_SALT}:{query_id}".encode()).hexdigest()
    return int(digest[:8], 16) % 5 == 1


def evaluate_additive_shadow(data: Any, *, limit: int = 10
                             ) -> dict[str, Any]:
    """Run the frozen reserve-slice protocol on SQuAD-shaped data."""
    documents, questions = parse_squad(data)
    index = ContentIndex(max_entries=max(10000, len(documents)))
    for doc in documents:
        index.register("squad-dev", doc["id"], title=doc["title"],
                       body=doc["body"])
    sampled = [q for q in questions if in_reserve_sample(q["id"])]
    eligible = [q for q in sampled
                if len(_unique_terms(q["query"])) <= MAX_TERMS]
    fired = failing = passing = 0
    failing_shadow_hits = passing_shadow_hits = 0
    passing_regressions = only_shadow = only_baseline = 0
    nonrescue_total = nonrescue_identical = 0
    default_unchanged = 0
    base_hits = shadow_hits = 0
    latencies_ms: list[float] = []
    for item in eligible:
        query, gold = item["query"], item["gold"]
        baseline = [h["id"] for h in index.search(query, limit=limit)]
        start = time.perf_counter()
        shadow = search_stopwords_additive(index, query, limit=limit)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        shadow_ids = [h["id"] for h in shadow]
        rescue = bool(shadow and shadow[0]["stopword_additive"])
        default_unchanged += [h["id"] for h in index.search(
            query, limit=limit)] == baseline
        base_hit, shadow_hit = gold in baseline, gold in shadow_ids
        base_hits += base_hit
        shadow_hits += shadow_hit
        only_shadow += shadow_hit and not base_hit
        only_baseline += base_hit and not shadow_hit
        if rescue:
            fired += 1
        else:
            nonrescue_total += 1
            nonrescue_identical += shadow_ids == baseline
        if base_hit:
            passing += 1
            passing_shadow_hits += shadow_hit
            passing_regressions += not shadow_hit
        else:
            failing += 1
            failing_shadow_hits += shadow_hit
    n = len(eligible)
    discordant = only_shadow + only_baseline
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_shadow, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)] \
        if latencies_ms else 0.0
    gate = {
        "fired_at_least_30": fired >= 30,
        "failing_recall_above_zero": bool(
            failing and failing_shadow_hits > 0),
        "sign_test_p_below_0_01": p_value < 0.01,
        "zero_passing_regressions": passing_regressions == 0,
        "nonrescue_identical_all": nonrescue_identical
        == nonrescue_total,
        "default_unchanged_all": default_unchanged == n,
    }
    return {
        "protocol": "AZTI-20 reserve slice 1 shadow "
                    "(hash % 5 == 1, slices 2/3/4 untouched)",
        "documents": len(documents),
        "questions_total": len(questions),
        "sampled": len(sampled),
        "ineligible_over_20_terms": len(sampled) - n,
        "eligible": n,
        "rescue_fired": fired,
        "failing_queries": failing,
        "failing_baseline_recall_at_10": 0.0 if failing else None,
        "failing_shadow_recall_at_10": (
            failing_shadow_hits / failing if failing else None),
        "passing_queries": passing,
        "passing_shadow_recall_at_10": (
            passing_shadow_hits / passing if passing else None),
        "passing_regressions": passing_regressions,
        "overall_baseline_recall_at_10": base_hits / n if n else None,
        "overall_shadow_recall_at_10": shadow_hits / n if n else None,
        "only_shadow": only_shadow,
        "only_baseline": only_baseline,
        "sign_test_p_one_sided": p_value,
        "nonrescue_identical": nonrescue_identical,
        "nonrescue_total": nonrescue_total,
        "default_unchanged": default_unchanged,
        "shadow_p95_ms": p95,
        "gate": gate,
        "gate_met": all(gate.values()),
        "promotion": "none: shadow only, default unchanged; "
                     "promotion needs a real consenting corpus "
                     "and Lucas's decision",
    }
