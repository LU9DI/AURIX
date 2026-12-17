# Multi-hop expansion (opt-in, 2026-12-16)

## Problem

Single-pass relaxed retrieval recovers a document sharing terms
with the query, but a two-hop question needs evidence fragmented
across documents: the second support often shares **no** term
with the query, only a bridge entity named in the first support.
No candidate mode can return a zero-query-term document in one
pass. (Idea: Gemini, 2026-12-16; no prior multi-hop code or
experiment existed in this repo.)

## Design

`aurix.multihop.search_multihop(index, query)` — caller-side
wrapper, opt-in only. `ContentIndex.search` and every default
are unchanged; nothing is deleted or re-indexed.

1. Stage 1: ordinary search (active baseline: `current` +
   `relaxed`).
2. Bridge terms from the top-3 stage-1 hits (title+body):
   not query terms, not stopwords, length >= 3, and present in
   at least two indexed documents (a bridge must lead
   somewhere; unique tokens are dead ends and drift sources).
   Scored `tf * log(1 + N/df)`, weighted by stage-1 rank, top 5.
3. Stage 2: ordinary search over the bridge terms; the relaxed
   fallback drops majority terms, containing topic drift.
4. Reciprocal-rank fusion (k=60). Stage-2-only hits carry
   `hop=2` and the `bridge_terms` used, for auditability.

## Pre-registered experiment (frozen before first execution)

New deterministic synthetic fixture
(`aurix/evaluation/multihop.py`), 60 two-hop cases; the spent
NFCorpus/FiQA/ArguAna sets are not touched or re-tuned on.
Support-1 shares query terms and names the bridge entity;
support-2 holds bridge + outcome, sharing no query term in 40
cases (unreachable in one pass) and one outcome term in 20
cases (already complete in one pass — no-regression arm).
Planted drift per case: 3 topic-sharing documents naming false
bridges, 3 false-bridge targets, generic majority-term filler.

Gate, frozen before running:

- complete-support Recall@10 delta **>= +0.08** vs the relaxed
  single pass;
- one-sided paired sign test **p < 0.01**;
- multi-hop **p95 latency < 80 ms**/query on the fixture;
- no already-complete case lost (`only_baseline == 0`).

Reproduce: `python research/retrieval-quality/run_multihop.py`
(prints JSON). The same gate is asserted in
`tests/test_multihop.py`, so CI green is gate evidence.

## Limits / promotion

Synthetic evidence measures the mechanism, not real-world
quality: bridge entities here are exact rare tokens, real text
has paraphrase, polysemy and drift the fixture only gestures
at. Promotion to any default needs a real consenting corpus
(beyond BEIR) and Lucas's decision — same gate as bm25. Until
then this stays opt-in.
