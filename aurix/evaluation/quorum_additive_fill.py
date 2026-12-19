"""Quorum additive baseline fill: one lever on fixed dev.

Pre-registered in docs/QUORUM_ADDITIVE_FILL_DEV.md before measuring:
dev = spent SQuAD slices 2+3 only, slice 4 untouched reserve.
Lever: quorum candidates first, remaining slots filled from the
baseline top-limit (no duplicates). Margin n-1, ranking and pool
untouched; default behavior unchanged (opt-in flag only).

Frozen dev success threshold (all required): additive hits >=
baseline hits + 1, additive hits > current hits, regressions vs
baseline <= 4, wins vs baseline >= 4. Even a pass is spent-dev
signal only: promotion stays blocked without Lucas's real
consented corpus (LGPD consent_basis per source) plus sealed
qrels (sha256_qrels_sealed).
"""

from __future__ import annotations

from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.quorum_shadow import in_slice_sample
from aurix.evaluation.stopword_shadow import MAX_TERMS, _unique_terms, parse_squad
from aurix.quorum_search import search_quorum

DEV_SLICES = (2, 3)
THRESHOLD = {
    "min_net_hits_vs_baseline": 1,
    "must_beat_current": True,
    "max_regressions_vs_baseline": 4,
    "min_wins_vs_baseline": 4,
}


def evaluate_additive_fill_dev(data: Any, *,
                               limit: int = 10) -> dict[str, Any]:
    """Fixed dev = spent slices 2+3. One lever: additive fill."""
    documents, questions = parse_squad(data)
    index = ContentIndex(max_entries=max(10000, len(documents)))
    for doc in documents:
        index.register("squad-dev", doc["id"], title=doc["title"],
                       body=doc["body"])
    eligible = [q for q in questions
                if any(in_slice_sample(q["id"], s) for s in DEV_SLICES)
                and len(_unique_terms(q["query"])) <= MAX_TERMS]
    arms = {"baseline": 0, "current_replace": 0, "additive_fill": 0}
    fired = filled_queries = filled_slots = 0
    regressions = {"current": 0, "additive": 0}
    wins = {"current": 0, "additive": 0}
    for item in eligible:
        query, gold = item["query"], item["gold"]
        baseline = [h["id"] for h in index.search(query, limit=limit)]
        current_hits = search_quorum(index, query, limit=limit)
        current = [h["id"] for h in current_hits]
        additive_hits = search_quorum(index, query, limit=limit,
                                      fill_with_baseline=True)
        additive = [h["id"] for h in additive_hits]
        fired += bool(current_hits
                      and current_hits[0]["quorum_applied"])
        fills = sum(1 for h in additive_hits if h.get("baseline_fill"))
        filled_queries += bool(fills)
        filled_slots += fills
        base_hit = gold in baseline
        for name, ids in (("baseline", baseline),
                          ("current_replace", current),
                          ("additive_fill", additive)):
            arms[name] += gold in ids
        for key, ids in (("current", current),
                         ("additive", additive)):
            hit = gold in ids
            regressions[key] += base_hit and not hit
            wins[key] += hit and not base_hit
    n = len(eligible)
    checks = {
        "net_hits_vs_baseline":
            arms["additive_fill"] - arms["baseline"],
        "beats_current":
            arms["additive_fill"] > arms["current_replace"],
        "regressions_ok":
            regressions["additive"]
            <= THRESHOLD["max_regressions_vs_baseline"],
        "wins_ok":
            wins["additive"] >= THRESHOLD["min_wins_vs_baseline"],
    }
    passed = (checks["net_hits_vs_baseline"]
              >= THRESHOLD["min_net_hits_vs_baseline"]
              and checks["beats_current"] and checks["regressions_ok"]
              and checks["wins_ok"])
    return {
        "protocol": "quorum additive fill fixed dev slices 2+3 "
                    "(spent); slice 4 untouched reserve",
        "dev_slices": list(DEV_SLICES),
        "eligible": n,
        "fired": fired,
        "filled_queries": filled_queries,
        "filled_slots": filled_slots,
        "recall_at_10": {k: (v / n if n else None)
                         for k, v in arms.items()},
        "hits": arms,
        "wins_vs_baseline": wins,
        "regressions_vs_baseline": regressions,
        "lever": "quorum candidates first, fill remaining slots "
                 "from baseline top-limit; margin/ranking untouched",
        "threshold_preregistered": THRESHOLD,
        "checks": checks,
        "verdict": "dev_pass" if passed else "dev_negative",
        "promotion_blockers": [
            "real consented corpus absent: no LGPD consent_basis "
            "manifest for Lucas real-use sources",
            "sealed qrels absent: no sha256_qrels_sealed",
            "slice 4 reserve not measured; dev result cannot promote",
        ],
        "promotion": "blocked",
    }
