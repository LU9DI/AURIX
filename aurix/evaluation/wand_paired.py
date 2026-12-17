"""Paired WAND-vs-full-OR harness (opt-in shadow, 2026-12-17).

#179 added exact WAND pruning (``aurix.exact_or_topk``) with a
single synthetic pruning case and randomised equivalence against
a test-local accumulation.  This harness is the paired check on
real ``ContentIndex`` postings: for each query, the SAME capped
OR postings (majority-term cap, duplicate query terms and
``exclude`` exactly as ``_relaxed_fallback`` under the
``current`` ranking) are scored by (a) full OR accumulation over
the whole union and (b) WAND, interleaved AB/BA over repeated
timed runs, and the report pins top-k identity, documents
evaluated/pruned, posting entries pruned and median latency per
arm.  Postings are rebuilt read-only from the public
``entries()`` (title token +10, body token +1, same
accent/case folding as ``aurix.content_index._tokens``); tests
cross-check the full arm against ``search`` itself (an OOV term
forces the relaxed fallback) so a drift in that replication
fails loudly instead of validating WAND against a fiction.

Tie-break: since #180 ``search`` breaks equal scores by
canonical ``(source, id)``, never ingestion sequence.  WAND
orders by its ``seq`` argument, so this harness assigns ``seq``
as the canonical rank of ``(source, id)`` -- the adapter any
wiring must use; feeding ingestion sequence would diverge from
``search`` on equal scores (pinned in tests).  Ordered-posting
build time is reported separately from query latency: it is the
amortised structure a wiring would maintain incrementally, and
a single cold query does not win.

Scope limits: ``current`` ranking only (idf/bm25 contributions
are per-document; WAND would need those values supplied, per
#179).  This validates the relaxed-fallback accumulation, not
the AND path, dedupe or promotion.  Nothing is wired into
``search``; the default is byte-identical and no spent holdout
(NFCorpus/FiQA/ArguAna/SQuAD) is touched.  Wiring/promotion
still needs the pre-registered untouched-corpus gate and
Lucas's decision (docs/WAND_PAIRED.md).
"""

from __future__ import annotations

import heapq
import random
import re
import statistics
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.content_index import ContentIndex
from aurix.exact_or_topk import build_ordered_postings, exact_or_topk

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_QUERIES = 1000
_MAX_REPEATS = 100


def _tokens(text: str) -> list[str]:
    """Same accent/case folding as aurix.content_index._tokens."""
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _postings(index: ContentIndex):
    """Rebuild (postings, canonical seq, n_docs) from entries()."""
    entries = index.entries()
    keys = sorted((e["source"], e["id"]) for e in entries)
    seq = {key: rank for rank, key in enumerate(keys)}
    postings: dict[str, dict[tuple[str, str], int]] = {}
    for entry in entries:
        key = (entry["source"], entry["id"])
        scores: Counter = Counter()
        for token in _tokens(entry["title"]):
            scores[token] += 10
        for token in _tokens(entry["body"]):
            scores[token] += 1
        for term, score in scores.items():
            postings.setdefault(term, {})[key] = score
    return postings, seq, len(entries)


def _capped(postings, terms, n_docs):
    """Present-term postings after the majority-term cap.

    Mirrors ``_relaxed_fallback``: one posting per query-term
    occurrence (duplicates score repeatedly), terms in over
    half the documents dropped unless every present term is
    majority, in which case the rarest one is used.
    """
    present = [postings[t] for t in terms if postings.get(t)]
    if not present or not n_docs:
        return []
    capped = [p for p in present if len(p) * 2 <= n_docs]
    return capped or [min(present, key=len)]


def _full_or(capped, *, limit, exclude):
    """Full accumulation + top-k, canonical tie-break (#180)."""
    scores: dict[tuple[str, str], int] = {}
    matched: dict[tuple[str, str], int] = {}
    entries_scanned = 0
    for posting in capped:
        for key, score in posting.items():
            entries_scanned += 1
            if key in exclude:
                continue
            scores[key] = scores.get(key, 0) + score
            matched[key] = matched.get(key, 0) + 1
    ranked = heapq.nsmallest(
        limit, scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "topk": [(key, score, matched[key]) for key, score in ranked],
        "evaluated_docs": len(scores),
        "entries_scanned": entries_scanned,
    }


def paired_wand_report(index: ContentIndex, queries, *,
                       limit: int = 10, repeats: int = 5,
                       exclude=()) -> dict[str, Any]:
    """Paired full-OR vs WAND report over the same index/queries.

    Deterministic in every field except the ``*_ns`` latencies
    and ``speedup``.  Arms are timed interleaved (AB, BA, AB...)
    after one untimed warmup pair per query, so slow drift does
    not systematically favour either arm.
    """
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if type(repeats) is not int or not 1 <= repeats <= _MAX_REPEATS:
        raise ValueError(f"repeats must be an int in 1..{_MAX_REPEATS}")
    queries = list(queries)
    if not 1 <= len(queries) <= _MAX_QUERIES or any(
            not isinstance(q, str) for q in queries):
        raise ValueError(
            f"queries must be 1..{_MAX_QUERIES} strings")
    excluded = frozenset(exclude)
    postings, seq, n_docs = _postings(index)

    rows = []
    for query in queries:
        terms = _tokens(query)
        capped = _capped(postings, terms, n_docs)
        union = set()
        for posting in capped:
            union |= set(posting)
        union -= excluded

        start = time.perf_counter_ns()
        ordered = build_ordered_postings(capped, seq=seq)
        build_ns = time.perf_counter_ns() - start

        def run_full():
            return _full_or(capped, limit=limit, exclude=excluded)

        def run_wand():
            return exact_or_topk(
                ordered, limit=limit, exclude=excluded)

        full, wand = run_full(), run_wand()  # untimed warmup pair
        full_ns, wand_ns = [], []
        for rep in range(repeats):
            arms = ((run_full, full_ns), (run_wand, wand_ns))
            if rep % 2:
                arms = arms[::-1]
            for run, sink in arms:
                start = time.perf_counter_ns()
                run()
                sink.append(time.perf_counter_ns() - start)
        full_median = statistics.median(full_ns)
        wand_median = statistics.median(wand_ns)
        rows.append({
            "query": query,
            "terms": terms,
            "capped_terms": len(capped),
            "union_docs": len(union),
            "entries_total": wand["entries_total"],
            "identical": full["topk"] == wand["candidates"],
            "full": {
                "topk": full["topk"],
                "evaluated_docs": full["evaluated_docs"],
                "entries_scanned": full["entries_scanned"],
                "median_ns": full_median,
            },
            "wand": {
                "topk": wand["candidates"],
                "evaluated_docs": wand["evaluated"],
                "pruned_docs": len(union) - wand["evaluated"],
                "pruned_entries": wand["pruned_entries"],
                "build_ns": build_ns,
                "median_ns": wand_median,
            },
            "speedup": (full_median / wand_median
                        if wand_median else None),
        })

    speedups = [r["speedup"] for r in rows if r["speedup"]]
    return {
        "docs": n_docs,
        "queries": len(rows),
        "limit": limit,
        "repeats": repeats,
        "tie_break": "canonical (source, id) rank as WAND seq",
        "identical_queries": sum(r["identical"] for r in rows),
        "all_identical": all(r["identical"] for r in rows),
        "union_docs_total": sum(r["union_docs"] for r in rows),
        "full_evaluated_total": sum(
            r["full"]["evaluated_docs"] for r in rows),
        "wand_evaluated_total": sum(
            r["wand"]["evaluated_docs"] for r in rows),
        "wand_pruned_docs_total": sum(
            r["wand"]["pruned_docs"] for r in rows),
        "wand_pruned_entries_total": sum(
            r["wand"]["pruned_entries"] for r in rows),
        "entries_total": sum(r["entries_total"] for r in rows),
        "full_median_ns_total": sum(
            r["full"]["median_ns"] for r in rows),
        "wand_median_ns_total": sum(
            r["wand"]["median_ns"] for r in rows),
        "wand_build_ns_total": sum(
            r["wand"]["build_ns"] for r in rows),
        "median_speedup": (statistics.median(speedups)
                           if speedups else None),
        "rows": rows,
    }


def synthetic_paired_corpus(*, n_docs: int = 6000, n_queries: int = 48,
                            seed: int = 20261217):
    """Deterministic skewed synthetic corpus + queries.

    Zipf-weighted vocabulary (120 terms), 2 title + 18 body
    tokens per document, 3-term queries from the same weights:
    head terms hit the majority cap, shared/title hits create
    the score skew WAND prunes on, and equal scores are common
    enough to exercise the canonical tie-break.  Synthetic only;
    it measures pruning mechanics, not retrieval quality.
    """
    if type(n_docs) is not int or not 1 <= n_docs <= 10000:
        raise ValueError("n_docs must be an int in 1..10000")
    if type(n_queries) is not int or not 1 <= n_queries <= _MAX_QUERIES:
        raise ValueError(f"n_queries must be an int in 1..{_MAX_QUERIES}")
    rng = random.Random(seed)
    vocab = [f"termo{i}" for i in range(120)]
    weights = [1.0 / (i + 1) ** 0.9 for i in range(len(vocab))]
    index = ContentIndex()
    for i in range(n_docs):
        title = " ".join(rng.choices(vocab, weights, k=2))
        body = " ".join(rng.choices(vocab, weights, k=18))
        index.register("synthetic", f"doc{i:05d}",
                       title=title, body=body)
    queries = [" ".join(rng.choices(vocab, weights, k=3))
               for _ in range(n_queries)]
    return index, queries
