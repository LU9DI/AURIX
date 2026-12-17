"""Skew-measured WAND/OR dispatch (opt-in shadow, 2026-12-17).

#181 paired the exact WAND of #179 against full OR accumulation
on the same capped postings: identical top-k 48/48, but WAND
0.24x (slower) with 4.6% pruning on a Zipf corpus without the
score skew of #179's extreme case (10 docs at 30 vs 30,000 at
1, 99.97% pruned).  Neither path dominates, so a wiring would
have to choose per query from measured posting skew.  This
module is that dispatcher, shadow only: nothing is wired into
``search``, the default is byte-identical, no promotion, and no
spent holdout (NFCorpus/FiQA/ArguAna/SQuAD) is touched.

The decision is O(terms * head) over amortised per-term state
(ordered postings, maximum, top-head keys) built once by
:func:`build_dispatch_state` -- the structure a wiring would
maintain incrementally in register/replace/remove, with
canonical ``(source, id)`` rank as WAND ``seq`` (#180/#181).
Two measured quantities decide:

* ``theta_lb``: a proven lower bound on the k-th best score.
  The top-head keys of each capped term are scored exactly
  (dict lookups in the other postings); the ``limit``-th best
  probed score cannot exceed the true k-th best.  A document
  can be pruned only if the summed maxima of the terms it
  matches stay below theta, so the qualifying term subsets
  (maxima sum >= ``theta_lb``) bound what WAND must evaluate.
  Their expected size under term independence (posting length
  / docs) estimates the post-ramp evaluated count.  When one
  term's maximum alone reaches ``theta_lb`` -- the #181 Zipf
  regime, median theta 12 vs median maximum 13 -- every union
  document qualifies and OR wins by construction.
* ``predicted_iterations``: pointer-skip steps.  Pruning
  documents is not free in Python: with term postings
  interleaved in seq order the pivot advances one document at
  a time, so #179's extreme scores/lengths interleaved
  evaluate 10 documents yet take ~10k skip iterations and
  lose to OR (62ms vs 19.6ms locally); clustered by term (the
  #179 seq arrangement) the same skip jumps whole clusters
  and wins ~100x.  A stride-sampled (<=256 seqs/term)
  simulation of the pivot logic at ``theta_lb``, scaled to
  full entries, estimates those iterations in bounded time.
* ``ramp_fraction``: where theta is established.  Until
  ``limit`` high documents have been seen in seq order the
  threshold is low and WAND evaluates nearly everything, so
  skew alone does not win: #179's extreme case with the 10
  shared documents spread through the seq order evaluates
  28,501 of 30,010 documents.  The seq position of the
  ``limit``-th probed document scoring >= ``theta_lb``
  estimates that ramp; predicted evaluated is
  ``union_est * ramp + qualifying_est * (1 - ramp)``.

WAND is chosen only when the predicted cost beats OR with
margin: ``(predicted_evaluated * 4.5 + predicted_iterations
* 8) <= 0.5 * entries``.  The 4.5 is #181's measured
per-unit cost ratio (WAND ~2.14us per evaluated document vs
OR ~0.48us per scanned entry) and 8 the interleaved-extreme
skip-iteration ratio (~6.2us vs ~0.65us); the 0.5 absorbs
independence/ramp/sample estimation error.  Small unions
(<1024 entries), single-term and >10 distinct capped terms
always take OR (decision overhead / subset enumeration).
Both paths return the identical exact top-k (#179/#181), so a
wrong choice costs latency, never correctness.  Limits:
``current`` ranking only, exclude is honoured in the probe
and both paths but not in the union estimate, and the cost
constants are single-machine calibrations -- wiring/promotion
still needs the pre-registered untouched-corpus gate and
Lucas's decision (docs/WAND_DISPATCH.md).
"""

from __future__ import annotations

import bisect
import heapq
import itertools
import math
import random
import statistics
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.wand_paired import _capped, _full_or, _postings, _tokens
from aurix.exact_or_topk import build_ordered_postings, exact_or_topk

_HEAD = 128  # stored; probe uses a limit-scaled prefix
_MIN_ENTRIES = 1024
_MAX_DISTINCT_TERMS = 10
_WAND_COST_PER_EVAL = 4.5
_WAND_COST_PER_ITERATION = 8.0
_SAMPLE_SEQS = 256
_SAFETY = 0.5
_MAX_QUERIES = 1000
_MAX_REPEATS = 100


class DispatchState:
    """Amortised per-term state for one index snapshot."""

    def __init__(self, index: ContentIndex):
        self.postings, self.seq, self.n_docs = _postings(index)
        self.ordered = {}
        self.head = {}
        self.sample_seqs = {}
        for term, posting in self.postings.items():
            self.ordered[term] = build_ordered_postings(
                [posting], seq=self.seq)[0]
            seqs = self.ordered[term][0]
            stride = max(1, math.ceil(len(seqs) / _SAMPLE_SEQS))
            self.sample_seqs[term] = seqs[::stride]
            self.head[term] = tuple(
                key for key, _score in heapq.nlargest(
                    _HEAD, posting.items(),
                    key=lambda kv: (kv[1], -self.seq[kv[0]])))


def build_dispatch_state(index: ContentIndex) -> DispatchState:
    return DispatchState(index)


def _capped_terms(state: DispatchState, terms):
    """Capped term names mirroring ``_relaxed_fallback``.

    Same majority cap as ``wand_paired._capped`` (which returns
    postings); names are kept here so per-term state can be
    reused and duplicate occurrences grouped by weight.
    """
    present = [t for t in terms if state.postings.get(t)]
    if not present or not state.n_docs:
        return []
    capped = [t for t in present
              if len(state.postings[t]) * 2 <= state.n_docs]
    return capped or [min(present,
                          key=lambda t: len(state.postings[t]))]


def _validate(limit, query=None):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if query is not None and not isinstance(query, str):
        raise ValueError("query must be a string")


def _predicted_iterations(state, distinct, maxima, theta):
    """Scaled pivot-skip iterations from sampled seq positions.

    Simulates exact_or_topk's pivot logic on stride-sampled
    posting seqs at fixed ``theta`` (ramp is modelled
    separately), counting iterations; each sampled iteration
    stands for ``distinct_entries / sampled_entries`` real
    ones.  Clustered postings skip whole clusters in a few
    iterations; interleaved postings advance one document at
    a time and the count scales to ~entries/terms.
    """
    samples = [state.sample_seqs[t] for t in distinct]
    sampled = sum(len(s) for s in samples)
    if not sampled or theta <= 0:
        return float(sum(len(state.postings[t]) for t in distinct))
    pointers = [0] * len(samples)
    iterations = 0
    while iterations <= sampled + len(samples):
        active = [i for i in range(len(samples))
                  if pointers[i] < len(samples[i])]
        if not active:
            break
        iterations += 1
        active.sort(key=lambda i: samples[i][pointers[i]])
        cumulative = 0.0
        pivot = None
        for i in active:
            cumulative += maxima[i]
            if cumulative >= theta:
                pivot = samples[i][pointers[i]]
                break
        if pivot is None:
            break
        if pivot > samples[active[0]][pointers[active[0]]]:
            for i in active:
                if samples[i][pointers[i]] < pivot:
                    pointers[i] = bisect.bisect_left(
                        samples[i], pivot, pointers[i])
            continue
        for i in active:
            if samples[i][pointers[i]] == pivot:
                pointers[i] += 1
    distinct_entries = sum(
        len(state.postings[t]) for t in distinct)
    return iterations * distinct_entries / sampled


def dispatch_decision(state: DispatchState, query: str, *,
                      limit: int = 10, exclude=()) -> dict[str, Any]:
    """Measured-skew choice between ``"wand"`` and ``"or"``."""
    _validate(limit, query)
    excluded = frozenset(exclude)
    capped = _capped_terms(state, _tokens(query))
    # Cross-check the name-level cap against the paired harness
    # cap: drift between the two replications must fail loudly.
    assert [state.postings[t] for t in capped] == _capped(
        state.postings, _tokens(query), state.n_docs)
    weights: dict[str, int] = {}
    for term in capped:
        weights[term] = weights.get(term, 0) + 1
    entries = sum(len(state.postings[t]) for t in capped)
    decision: dict[str, Any] = {
        "query": query,
        "capped_terms": capped,
        "distinct_terms": len(weights),
        "entries_total": entries,
        "docs": state.n_docs,
        "limit": limit,
        "choice": "or",
        "reason": "or_predicted_win",
        "theta_lb": 0,
        "term_maxima": [],
        "ramp_fraction": 1.0,
        "qualifying_docs_est": float(entries),
        "union_docs_est": float(entries),
        "predicted_evaluated": float(entries),
        "predicted_iterations": None,
        "predicted_cost_ratio": None,
        "probe_docs": 0,
    }
    if not capped:
        decision["reason"] = "empty"
        return decision
    if len(weights) < 2:
        decision["reason"] = "single_term"
        return decision
    if entries < _MIN_ENTRIES:
        decision["reason"] = "small_union"
        return decision
    if len(weights) > _MAX_DISTINCT_TERMS:
        decision["reason"] = "too_many_terms"
        return decision

    distinct = list(weights)
    maxima = [weights[t] * state.ordered[t][3] for t in distinct]
    probs = [len(state.postings[t]) / state.n_docs for t in distinct]
    probe = set()
    probe_head = max(16, 2 * limit)
    for term in distinct:
        probe.update(k for k in state.head[term][:probe_head]
                     if k not in excluded)
    weighted = [(weights[t], state.postings[t]) for t in distinct]
    scored = []
    for key in probe:
        score = 0
        for weight, posting in weighted:
            score += weight * posting.get(key, 0)
        scored.append((score, state.seq[key]))
    scores = sorted((s for s, _seq in scored), reverse=True)
    theta = scores[limit - 1] if len(scores) >= limit else 0
    high_seqs = sorted(seq for s, seq in scored
                       if theta > 0 and s >= theta)
    ramp = ((high_seqs[limit - 1] + 1) / state.n_docs
            if len(high_seqs) >= limit else 1.0)
    qualifying = 0.0
    if theta > 0:
        for size in range(1, len(distinct) + 1):
            for subset in itertools.combinations(
                    range(len(distinct)), size):
                if sum(maxima[i] for i in subset) < theta:
                    continue
                prob = 1.0
                for i in range(len(distinct)):
                    prob *= probs[i] if i in subset else 1 - probs[i]
                qualifying += state.n_docs * prob
    union_est = state.n_docs * (1 - math.prod(
        1 - p for p in probs))
    predicted = union_est * ramp + qualifying * (1 - ramp)
    ratio = predicted * _WAND_COST_PER_EVAL / entries
    iterations = None
    if ratio <= _SAFETY:
        # Only a candidate WAND win pays for the iteration
        # simulation; when evaluated cost alone already loses,
        # iterations can only raise the ratio, so the reported
        # ratio is a lower bound and dispatch stays cheap on
        # the OR path it is about to take.
        iterations = _predicted_iterations(
            state, distinct, maxima, theta)
        ratio += iterations * _WAND_COST_PER_ITERATION / entries
    decision.update({
        "theta_lb": theta,
        "term_maxima": maxima,
        "ramp_fraction": ramp,
        "qualifying_docs_est": qualifying,
        "union_docs_est": union_est,
        "predicted_evaluated": predicted,
        "predicted_iterations": iterations,
        "predicted_cost_ratio": ratio,
        "probe_docs": len(probe),
    })
    if ratio <= _SAFETY:
        decision["choice"] = "wand"
        decision["reason"] = "wand_predicted_win"
    return decision


def dispatch_search(state: DispatchState, query: str, *,
                    limit: int = 10, exclude=()) -> dict[str, Any]:
    """Exact top-k via the dispatcher's chosen path only."""
    excluded = frozenset(exclude)
    decision = dispatch_decision(
        state, query, limit=limit, exclude=excluded)
    capped = decision["capped_terms"]
    if decision["choice"] == "wand":
        result = exact_or_topk(
            [state.ordered[t] for t in capped],
            limit=limit, exclude=excluded)
        return {
            "decision": decision,
            "path": "wand",
            "topk": result["candidates"],
            "evaluated_docs": result["evaluated"],
            "pruned_entries": result["pruned_entries"],
            "entries_total": result["entries_total"],
        }
    result = _full_or(
        [state.postings[t] for t in capped],
        limit=limit, exclude=excluded)
    return {
        "decision": decision,
        "path": "or",
        "topk": result["topk"],
        "evaluated_docs": result["evaluated_docs"],
        "pruned_entries": 0,
        "entries_total": result["entries_scanned"],
    }


def dispatch_report(index: ContentIndex, queries, *,
                    limit: int = 10, repeats: int = 5,
                    exclude=()) -> dict[str, Any]:
    """Dispatch vs always-OR timing, WAND identity cross-check.

    Deterministic in every field except the ``*_ns`` latencies
    and ``speedup``.  Dispatch (decision included) and full OR
    are timed interleaved AB/BA after one warmup pair; WAND
    runs untimed once per query so top-k identity is pinned
    across all three paths even where dispatch chooses OR.
    State build time is reported separately (amortised).
    """
    _validate(limit)
    if type(repeats) is not int or not 1 <= repeats <= _MAX_REPEATS:
        raise ValueError(f"repeats must be an int in 1..{_MAX_REPEATS}")
    queries = list(queries)
    if not 1 <= len(queries) <= _MAX_QUERIES or any(
            not isinstance(q, str) for q in queries):
        raise ValueError(f"queries must be 1..{_MAX_QUERIES} strings")
    excluded = frozenset(exclude)
    start = time.perf_counter_ns()
    state = build_dispatch_state(index)
    build_ns = time.perf_counter_ns() - start

    rows = []
    for query in queries:
        capped = _capped_terms(state, _tokens(query))
        postings = [state.postings[t] for t in capped]

        def run_dispatch():
            return dispatch_search(
                state, query, limit=limit, exclude=excluded)

        def run_full():
            return _full_or(postings, limit=limit, exclude=excluded)

        dispatched, full = run_dispatch(), run_full()
        wand = exact_or_topk(
            [state.ordered[t] for t in capped],
            limit=limit, exclude=excluded)
        dispatch_ns, full_ns = [], []
        for rep in range(repeats):
            arms = ((run_dispatch, dispatch_ns), (run_full, full_ns))
            if rep % 2:
                arms = arms[::-1]
            for run, sink in arms:
                start = time.perf_counter_ns()
                run()
                sink.append(time.perf_counter_ns() - start)
        dispatch_median = statistics.median(dispatch_ns)
        full_median = statistics.median(full_ns)
        rows.append({
            "query": query,
            "choice": dispatched["path"],
            "reason": dispatched["decision"]["reason"],
            "theta_lb": dispatched["decision"]["theta_lb"],
            "term_maxima": dispatched["decision"]["term_maxima"],
            "ramp_fraction": dispatched["decision"]["ramp_fraction"],
            "predicted_evaluated":
                dispatched["decision"]["predicted_evaluated"],
            "predicted_iterations":
                dispatched["decision"]["predicted_iterations"],
            "predicted_cost_ratio":
                dispatched["decision"]["predicted_cost_ratio"],
            "probe_docs": dispatched["decision"]["probe_docs"],
            "entries_total": dispatched["decision"]["entries_total"],
            "identical": (
                dispatched["topk"] == full["topk"]
                == wand["candidates"]),
            "dispatch_topk": dispatched["topk"],
            "full_topk": full["topk"],
            "wand_topk": wand["candidates"],
            "dispatch_evaluated": dispatched["evaluated_docs"],
            "full_evaluated": full["evaluated_docs"],
            "wand_evaluated": wand["evaluated"],
            "dispatch_pruned_entries": dispatched["pruned_entries"],
            "wand_pruned_entries": wand["pruned_entries"],
            "dispatch_median_ns": dispatch_median,
            "full_median_ns": full_median,
            "speedup": (full_median / dispatch_median
                        if dispatch_median else None),
        })
    speedups = [r["speedup"] for r in rows if r["speedup"]]
    return {
        "docs": state.n_docs,
        "queries": len(rows),
        "limit": limit,
        "repeats": repeats,
        "build_ns": build_ns,
        "wand_choices": sum(r["choice"] == "wand" for r in rows),
        "or_choices": sum(r["choice"] == "or" for r in rows),
        "identical_queries": sum(r["identical"] for r in rows),
        "all_identical": all(r["identical"] for r in rows),
        "dispatch_evaluated_total": sum(
            r["dispatch_evaluated"] for r in rows),
        "full_evaluated_total": sum(
            r["full_evaluated"] for r in rows),
        "wand_evaluated_total": sum(
            r["wand_evaluated"] for r in rows),
        "entries_total": sum(r["entries_total"] for r in rows),
        "dispatch_median_ns_total": sum(
            r["dispatch_median_ns"] for r in rows),
        "full_median_ns_total": sum(
            r["full_median_ns"] for r in rows),
        "median_speedup": (statistics.median(speedups)
                           if speedups else None),
        "rows": rows,
    }


def synthetic_skew_corpus():
    """#179-extreme synthetic: 10 shared title docs, 30k singles.

    Canonical ids put the shared documents first and cluster
    singles by term in seq order, as in #179's seq arrangement;
    tests show the same scores/lengths interleaved or spread
    dispatching to OR instead.  Synthetic only; it measures
    dispatch mechanics, not quality.
    """
    index = ContentIndex(max_entries=40_000)
    for i in range(10):
        index.register("synthetic", f"0-shared{i:02d}",
                       title="alfa beta gama", body="")
    for term in ("alfa", "beta", "gama"):
        for i in range(10_000):
            index.register("synthetic", f"{term}-single{i:05d}",
                           title="", body=term)
    return index, ["alfa beta gama"]


def synthetic_flat_corpus(*, n_docs: int = 6000, n_queries: int = 48,
                          seed: int = 7):
    """Uniform no-skew synthetic: flat body-only scores.

    200-term uniform vocabulary, 20 body tokens per document,
    3-term queries: maxima sit at the k-th score, so no subset
    prunes and dispatch must stay on OR.  Synthetic only.
    """
    if type(n_docs) is not int or not 1 <= n_docs <= 10000:
        raise ValueError("n_docs must be an int in 1..10000")
    if type(n_queries) is not int or not 1 <= n_queries <= _MAX_QUERIES:
        raise ValueError(f"n_queries must be an int in 1..{_MAX_QUERIES}")
    rng = random.Random(seed)
    vocab = [f"termo{i}" for i in range(200)]
    index = ContentIndex()
    for i in range(n_docs):
        index.register("synthetic", f"doc{i:05d}", title="",
                       body=" ".join(rng.choices(vocab, k=20)))
    queries = [" ".join(rng.choices(vocab, k=3))
               for _ in range(n_queries)]
    return index, queries
