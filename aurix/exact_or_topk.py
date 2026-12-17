"""Exact OR top-k with WAND pruning (opt-in shadow, 2026-12-17).

Bottleneck: ``ContentIndex._relaxed_fallback`` accumulates scores
over the whole OR union before top-k selection.  #178 bounded
that scan with a candidate budget, but under truncation its
scores are lower bounds and quality is unmeasured.  This module
is the exact counterpart, NOT wired into ``search`` (default
byte-identical, no promotion): classic WAND document-at-a-time
pruning over posting lists ordered by ingestion sequence.  A
document is fully scored only when the summed per-term maximum
contributions of the terms that could still reach it can meet
the current k-th best score (ties included, so the
score-desc/seq-asc order matches full accumulation exactly);
otherwise pointers skip past it, and once even the total upper
bound cannot meet the threshold the scan stops.  The result is
therefore identical to full OR accumulation + top-k, while
``evaluated`` / ``pruned_entries`` measure the work avoided.

Postings are prepared once with :func:`build_ordered_postings`
(the amortised index structure a wiring would maintain
incrementally); :func:`exact_or_topk` then pays only for the
documents it evaluates.  Honest limits: contributions must be
non-negative (true for the ``current`` ranking's field-weighted
counts; idf/bm25 per-term contributions depend on the document,
so a caller must supply those per-document values, not raw
counts, to reuse this).  No spent holdout
(NFCorpus/FiQA/ArguAna/SQuAD) was touched; wiring/promotion
needs the pre-registered untouched-corpus gate and Lucas's
decision (docs/EXACT_OR_TOPK.md).
"""

from __future__ import annotations

import bisect
import heapq
import math
from collections.abc import Hashable, Iterable, Mapping, Sequence
from typing import Any

_MAX_LIMIT = 100_000


def build_ordered_postings(
    postings: Sequence[Mapping[Hashable, float]],
    *,
    seq: Mapping[Hashable, int],
) -> tuple[tuple[tuple[int, ...], tuple[Hashable, ...],
                   tuple[float, ...], float], ...]:
    """Validate and seq-order per-term ``key -> contribution``
    mappings into immutable posting lists for repeated queries.
    ``seq`` gives every key's tie-break sequence (lower wins)."""
    ordered = []
    for posting in postings:
        rows = []
        for key, score in posting.items():
            if type(score) is bool or not isinstance(
                    score, (int, float)) or not math.isfinite(score) \
                    or score < 0:
                raise ValueError(
                    "contributions must be finite numbers >= 0")
            key_seq = seq.get(key)
            if type(key_seq) is not int:
                raise ValueError("seq must map every key to an int")
            rows.append((key_seq, key, float(score)))
        if rows:
            rows.sort(key=lambda row: row[0])
            ordered.append((
                tuple(row[0] for row in rows),
                tuple(row[1] for row in rows),
                tuple(row[2] for row in rows),
                max(row[2] for row in rows),
            ))
    return tuple(ordered)


def exact_or_topk(
    ordered_postings: Sequence[tuple[Sequence[int],
                                     Sequence[Hashable],
                                     Sequence[float], float]],
    *,
    limit: int,
    exclude: Iterable[Hashable] = (),
) -> dict[str, Any]:
    """Exact top-``limit`` of OR accumulation, WAND-pruned.

    Takes the output of :func:`build_ordered_postings`.  Returns
    ``candidates`` as ``(key, score, matched_terms)`` in
    score-desc/seq-asc order -- identical to accumulating the
    whole union and taking the top ``limit`` -- plus
    ``evaluated`` (documents fully scored), ``pruned_entries``
    (posting entries never evaluated) and term/entry counts.
    """
    if type(limit) is not int or not 1 <= limit <= _MAX_LIMIT:
        raise ValueError(f"limit must be an int in 1..{_MAX_LIMIT}")
    excluded = frozenset(exclude)
    lists = list(ordered_postings)
    pointers = [0] * len(lists)
    entries_total = sum(len(rows[0]) for rows in lists)
    # Min-heap of the current top-k; top is the worst kept hit:
    # lowest score, and among equal scores the highest seq.  The
    # push counter keeps heap order off the (possibly
    # unorderable) keys when score and seq both tie.
    heap: list[tuple[float, int, int, Hashable, int, int]] = []
    pushed = 0
    evaluated = 0
    entries_evaluated = 0
    while True:
        active = [t for t in range(len(lists))
                  if pointers[t] < len(lists[t][0])]
        if not active:
            break
        theta = heap[0][0] if len(heap) == limit else -math.inf
        # Float sums of upper bounds may round a hair below a
        # reachable score; never prune within that tolerance.
        tolerance = 1e-12 * max(1.0, abs(theta)) \
            if math.isfinite(theta) else 0.0
        active.sort(key=lambda t: lists[t][0][pointers[t]])
        cumulative = 0.0
        pivot_seq = None
        for t in active:
            cumulative += lists[t][3]
            if cumulative >= theta - tolerance:
                pivot_seq = lists[t][0][pointers[t]]
                break
        if pivot_seq is None:
            break  # no remaining document can reach theta
        first_seq = lists[active[0]][0][pointers[active[0]]]
        if pivot_seq > first_seq:
            # Every document before the pivot is unreachable:
            # skip each pointer to its first entry at/after it.
            for t in active:
                if lists[t][0][pointers[t]] < pivot_seq:
                    pointers[t] = bisect.bisect_left(
                        lists[t][0], pivot_seq, pointers[t])
            continue
        # Evaluate the pivot document exactly, summing in the
        # caller's term order to match full accumulation.
        score = 0.0
        matched = 0
        pivot_key = None
        for t in range(len(lists)):
            seqs, keys, scores, _max = lists[t]
            if pointers[t] < len(seqs) \
                    and seqs[pointers[t]] == pivot_seq:
                if pivot_key is None:
                    pivot_key = keys[pointers[t]]
                elif keys[pointers[t]] != pivot_key:
                    # Distinct keys sharing one seq: evaluate the
                    # first key only; the other stays current and
                    # is the next pivot.
                    continue
                score += scores[pointers[t]]
                matched += 1
                pointers[t] += 1
        if pivot_key in excluded:
            continue
        evaluated += 1
        entries_evaluated += matched
        pushed += 1
        entry = (score, -pivot_seq, pushed, pivot_key, matched,
                 pivot_seq)
        if len(heap) < limit:
            heapq.heappush(heap, entry)
        elif score > heap[0][0] or (
                score == heap[0][0] and pivot_seq < -heap[0][1]):
            heapq.heapreplace(heap, entry)
    candidates = [
        (key, score, matched)
        for score, _neg, _pushed, key, matched, _seq in sorted(
            heap, key=lambda entry: (-entry[0], entry[5]))]
    return {
        "candidates": candidates,
        "evaluated": evaluated,
        "pruned_entries": entries_total - entries_evaluated,
        "entries_total": entries_total,
        "terms_total": len(lists),
        "limit": limit,
    }

