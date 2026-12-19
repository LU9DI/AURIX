"""Quorum loss diagnosis: pruning vs ordering, one lever on fixed dev.

Slices 2+3 of SQuAD dev are spent (#196/#197) and are used here only
as a fixed dev set for diagnosis/tuning. Slice 4 stays untouched as
reserve. Nothing here promotes: promotion still needs Lucas's real
consented corpus (LGPD consent_basis per source) plus sealed qrels
(sha256_qrels_sealed) per docs/REAL_CORPUS_PROMOTION_SPEC.md, neither
of which exists yet.

Classification of a fired loss (gold in baseline top-10, absent from
shadow top-10): if the quorum candidate count is <= limit, every
candidate was shown, so the gold was pruned by the quorum filter
(recall loss), not mis-ordered. If candidate count > limit, the gold
may be pruned or ranked below the cut (ordering-or-pruning).

One lever only: relax the pruning margin from n_present-1 to
max(2, n_present-2). Ranking weights are untouched.
"""

from __future__ import annotations

from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.quorum_shadow import in_slice_sample
from aurix.evaluation.stopword_shadow import MAX_TERMS, _unique_terms, parse_squad
from aurix.quorum_search import search_quorum

DEV_SLICES = (2, 3)


def classify_fired_records(records: list[dict[str, Any]],
                           *, limit: int = 10) -> dict[str, Any]:
    losses = [r for r in records if r["delta"] == -1]
    wins = [r for r in records if r["delta"] == 1]
    pruning = [r for r in losses
               if r["quorum_candidate_count"] <= limit]
    ordering_or_pruning = [r for r in losses
                           if r["quorum_candidate_count"] > limit]
    return {
        "fired": len(records),
        "wins": len(wins),
        "losses": len(losses),
        "ties": len(records) - len(wins) - len(losses),
        "losses_pruning": len(pruning),
        "losses_ordering_or_pruning": len(ordering_or_pruning),
        "loss_candidate_counts": sorted(
            r["quorum_candidate_count"] for r in losses),
        "verdict": ("pruning" if len(pruning) > len(ordering_or_pruning)
                    else "ordering-or-pruning"),
    }


def _relaxed_min_matched(index: Any, query: str) -> int | None:
    present = index.vocabulary_report(query)["present_terms"]
    if len(present) < 3:
        return None
    return max(2, len(present) - 2)


def evaluate_relaxed_margin_dev(data: Any, *, limit: int = 10) -> dict[str, Any]:
    """Fixed dev = spent slices 2+3. One lever: margin n-1 -> n-2."""
    documents, questions = parse_squad(data)
    index = ContentIndex(max_entries=max(10000, len(documents)))
    for doc in documents:
        index.register("squad-dev", doc["id"], title=doc["title"],
                       body=doc["body"])
    eligible = [q for q in questions
                if any(in_slice_sample(q["id"], s) for s in DEV_SLICES)
                and len(_unique_terms(q["query"])) <= MAX_TERMS]
    arms = {"baseline": 0, "current_n_minus_1": 0, "relaxed_n_minus_2": 0}
    fired_current = fired_relaxed = 0
    regressions = {"current": 0, "relaxed": 0}
    wins = {"current": 0, "relaxed": 0}
    for item in eligible:
        query, gold = item["query"], item["gold"]
        baseline = [h["id"] for h in index.search(query, limit=limit)]
        current_hits = search_quorum(index, query, limit=limit)
        current = [h["id"] for h in current_hits]
        mm = _relaxed_min_matched(index, query)
        relaxed_hits = (search_quorum(index, query, limit=limit,
                                      min_matched=mm)
                        if mm is not None else current_hits)
        relaxed = [h["id"] for h in relaxed_hits]
        fired_current += bool(current_hits
                              and current_hits[0]["quorum_applied"])
        fired_relaxed += bool(relaxed_hits
                              and relaxed_hits[0]["quorum_applied"])
        base_hit = gold in baseline
        for name, ids in (("baseline", baseline),
                          ("current_n_minus_1", current),
                          ("relaxed_n_minus_2", relaxed)):
            arms[name] += gold in ids
        for key, ids in (("current", current), ("relaxed", relaxed)):
            hit = gold in ids
            regressions[key] += base_hit and not hit
            wins[key] += hit and not base_hit
    n = len(eligible)
    return {
        "protocol": "quorum diagnosis fixed dev slices 2+3 (spent); "
                    "slice 4 untouched reserve",
        "dev_slices": list(DEV_SLICES),
        "eligible": n,
        "fired_current": fired_current,
        "fired_relaxed": fired_relaxed,
        "recall_at_10": {k: (v / n if n else None)
                         for k, v in arms.items()},
        "hits": arms,
        "wins_vs_baseline": wins,
        "regressions_vs_baseline": regressions,
        "lever": "pruning margin n_present-1 -> max(2, n_present-2); "
                 "ranking untouched",
        "promotion_blockers": [
            "real consented corpus absent: no LGPD consent_basis "
            "manifest for Lucas real-use sources",
            "sealed qrels absent: no sha256_qrels_sealed",
            "slice 4 reserve not measured; dev result cannot promote",
        ],
        "promotion": "blocked",
    }
