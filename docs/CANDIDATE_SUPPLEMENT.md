# Candidate supplement for thin AND (opt-in) — pre-registered gate

Date: 2026-12-17. Status: opt-in only; `ContentIndex.search` and
every default are byte-identical. Nothing is promoted.

## Gap (dedupe check, live on main after #166)

Candidate generation is the measured bottleneck, and the active
baseline covers only half of it: `candidates="relaxed"` falls
back to OR only when the AND set is **empty**. A thin AND
(1..limit-1 hits) is returned as-is, so documents matching all
but one query term never become candidates. Existing slices do
not cover this: temporal dedupe (#162) collapses copies inside
the candidate set, multi-hop (#163) expands from stage-1 hits,
typo rescue (#164) fires only on empty results, phrase rerank
(#165) reorders only the baseline pool, exclude-before-relaxed
(#166) removes keys before the empty check. No quorum /
partial-match supplement existed in the repo.

## Mechanism

`aurix.candidate_supplement.search_supplemented(index, query, ...)`:

- Baseline AND first, unchanged order; no baseline hit is ever
  displaced. Empty AND returns the existing relaxed result
  untouched (no double fallback). AND with at least
  `min_candidates` hits (default: `limit`) is returned as-is.
- Only a thin AND is supplemented, from per-term searches over
  the present query terms. A supplement must match at least
  `min_matched` distinct terms (default quorum `n - 1`), so
  one-term noise cannot flood the freed slots as a naive OR
  would. Supplements rank by matched-term count, then summed
  per-term score, then `(source, id)`.
- Hits carry `candidate_origin` (`and`/`supplement`/`relaxed`),
  `matched_terms` and `query_term_count`. Supplement `score` is
  the summed per-term score, not comparable to AND scores.
- `candidate_audit(index, query, ...)` reports the candidate
  situation without changing results: AND count (100 cap
  flagged), empty/thin/full, quorum, partial-match pool size,
  matched-term histogram and quorum-eligible count.
- Bounded: at most 20 unique query terms, per-term pool at most
  100 (a partial match ranked below `pool` for every term is
  missed; the audit makes the bound visible).

## Gate (frozen before first execution)

NEW deterministic synthetic fixture
(`aurix/evaluation/candidate_supplement.py`); spent
NFCorpus/FiQA/ArguAna sets are not touched. 40 thin-AND queries
(3 terms, exactly one full-match document, target matching 2 of
3, 12 one-term distractors with higher raw score, 3 two-term
distractors with lower score). 20 full-AND control queries
(12 AND hits). 20 empty-AND control queries.

Pass requires ALL of:
- thin-arm target Recall@10 delta >= +0.50 vs relaxed baseline;
- one-sided paired sign test p < 0.01, zero baseline-only cases;
- full-AND arm identical to baseline 20/20 (hits and order);
- empty-AND arm identical to baseline 20/20 (hits and order);
- audit flags 40/40 thin queries as thin;
- p95 latency < 80 ms/query on this fixture.

Reproduce: `python research/retrieval-quality/run_candidate_supplement.py`.

## Honest limit / promotion gate

Planted thin-AND contrast proves the mechanism and guardrails,
not quality on real queries: whether all-but-one documents are
relevant in a real corpus, and whether quorum `n - 1` is the
right threshold, is exactly what a real measurement must decide.
Default stays unsupplemented. Promotion (or a different quorum)
requires a one-shot pre-registered gate on an untouched real
corpus + Lucas's decision — same gate as BM25/multi-hop/typo/
phrase/exclude. Spent holdouts are never reused.
