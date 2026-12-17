"""Opt-in additive stopword rescue: bounded slots, no substitution.

Diagnosis from the AZTI-20 shadow proof (#173, SQuAD dev slice
``hash % 5 == 0``, gate not met): the #171 rescue *replaces* the
relaxed OR baseline with the stopword-stripped AND, so a gold
document missing one content term of the question is excluded by
construction even when the relaxed baseline ranked it in the
top-10 (5 regressions among 1,204 baseline-passing queries,
against +95 recoveries among 893 failing).  The spent slice was
not re-inspected to design this variant; the mechanism alone
motivates it.

Design (opt-in only; ``ContentIndex.search`` and the #171
``search_stopwords`` are byte-identical).  When the rescue would
fire (original AND empty, removable stopwords present, stripped
AND non-empty), the rescue only *adds*: at most
``floor(limit * 3 / 10)`` of the slots (3 of 10) go to the best
stripped-AND hits not already in the baseline, interleaved
B,B,R; every other slot keeps the relaxed baseline in its
original order (baseline top-7 guaranteed at limit=10, before
dedupe frees deeper slots).  The baseline is the promoted
default and the rescue is unproven opt-in, so the rescue holds
the minority of slots -- a supplement, not a swap.  Outside that
condition the annotated baseline is returned unchanged.

This does NOT guarantee zero regressions by construction (a
baseline gold at ranks 8-10 can still be displaced); zero
regression on baseline-passing queries is a measured gate
criterion on the untouched reserve slice
(docs/STOPWORD_ADDITIVE_AZTI20.md), not a promise.  Bounded: at
most 20 distinct query terms, limit 1..100 (limit < 4 has no
rescue slot and returns the baseline).  Promotion needs a real
consenting corpus and Lucas's decision.
"""

from __future__ import annotations

from typing import Any

from aurix.stopword_search import _split, _validate

RESCUE_SLOT_SHARE = (3, 10)  # at most 3 of every 10 slots


def rescue_slots(limit: int) -> int:
    """Bounded rescue slot budget for a result limit."""
    numerator, denominator = RESCUE_SLOT_SHARE
    return limit * numerator // denominator


def search_stopwords_additive(index: Any, query: str, *,
                              limit: int = 10,
                              ranking: str = "current"
                              ) -> list[dict[str, Any]]:
    """Baseline, unless the stopword rescue fires -- then baseline
    preserved plus bounded stripped-AND additions.  Opt-in."""
    terms = _validate(query, limit, ranking)
    kept, removed = _split(terms)
    baseline = index.search(query, limit=limit, ranking=ranking)
    slots = rescue_slots(limit)
    fired = False
    hits: list[dict[str, Any]] = [
        {**hit, "candidate_origin": "baseline"} for hit in baseline]
    if removed and kept and slots:
        original_and = index.search(query, limit=1, ranking=ranking,
                                    candidates="and")
        rescue = [] if original_and else index.search(
            " ".join(kept), limit=limit, ranking=ranking,
            candidates="and")
        baseline_keys = {(h["source"], h["id"]) for h in baseline}
        additions = [h for h in rescue
                     if (h["source"], h["id"]) not in baseline_keys]
        # Empty baseline slots can be filled without displacing
        # anyone, so they extend the bounded budget.
        budget = max(slots, limit - len(baseline))
        if additions:
            fired = True
            additions = additions[:budget]
            kept_baseline = hits[:max(0, limit - len(additions))]
            merged: list[dict[str, Any]] = []
            base_iter = iter(kept_baseline)
            add_iter = iter(
                {**hit, "candidate_origin": "stopword_rescue"}
                for hit in additions)
            # Interleave B,B,R; exhaust either side in order.
            while len(merged) < limit:
                progressed = False
                for _ in range(2):
                    hit = next(base_iter, None)
                    if hit is not None and len(merged) < limit:
                        merged.append(hit)
                        progressed = True
                hit = next(add_iter, None)
                if hit is not None and len(merged) < limit:
                    merged.append(hit)
                    progressed = True
                if not progressed:
                    break
            hits = merged
    return [{**hit, "stopword_additive": fired,
             "removed_stopwords": removed if fired else [],
             "effective_query": " ".join(kept) if fired else query}
            for hit in hits]


def stopword_additive_audit(index: Any, query: str, *,
                            limit: int = 10,
                            ranking: str = "current") -> dict[str, Any]:
    """What the additive rescue would do, changing no result."""
    terms = _validate(query, limit, ranking)
    kept, removed = _split(terms)
    hits = search_stopwords_additive(index, query, limit=limit,
                                     ranking=ranking)
    baseline = index.search(query, limit=limit, ranking=ranking)
    return {
        "removed_stopwords": removed,
        "kept_terms": kept,
        "rescue_slots": rescue_slots(limit),
        "additive_applied": bool(
            hits and hits[0]["stopword_additive"]),
        "baseline_ids": [h["id"] for h in baseline],
        "result_ids": [h["id"] for h in hits],
        "order_changed": [h["id"] for h in baseline]
        != [h["id"] for h in hits],
    }
