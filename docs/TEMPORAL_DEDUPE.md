# Temporal dedupe (opt-in, 2026-12-16)

## Problem

`ContentIndex` refuses re-registering the same `source/id`, but the
same content re-ingested over time under other sources/ids (mirrors,
peer manifests, re-crawls) registers fine and every copy ranks
identically. Copies therefore flood the top-k and push distinct
documents out: in the reproduction fixture, 8 copies took 8 of the
top-10 slots. Duplicate documents are also a measured property of
real collections already recorded in this repo (40 duplicates among
3,633 NFCorpus documents, `docs/BEIR_NFCORPUS_HOLDOUT.md`).

## Design

`ContentIndex.search(..., dedupe="temporal")` — opt-in only; the
default `dedupe="none"` result is byte-identical to before.

- **Fingerprint at registration**: SHA-256 of the accent/case-folded
  title+body token sequence (the same normalization search uses),
  stored per entry, recomputed on `replace`, dropped on `remove`,
  carried through clone/absorb (manifest/frame import, load).
  Tokenless entries get no fingerprint and never group.
- **Collapse at search time only**: ranked candidates are grouped by
  fingerprint; each group takes one slot at its best rank and freed
  slots are filled from deeper candidates, under every ranking
  (`current`/`idf`/`bm25`) and candidate mode (`and`/`relaxed`).
- **Temporal representative**: the most recently registered copy
  (highest ingestion sequence; `replace` re-stamps it) represents
  the group. Entries carry no wall-clock timestamp, so ingestion
  order is the temporal order the index actually knows — no
  timestamp is invented.
- **Auditability**: the representative carries
  `duplicates_suppressed` (exact count) and `suppressed_ids`
  (`source/id`, oldest first, capped at 20).
- **Nothing deleted**: every copy stays registered, exportable and
  removable; default search still returns all copies. This is a
  presentation/ranking containment, not intake rejection.
- **Exact copies only**: edited versions, same-title/different-body
  and same-body/different-title documents keep their own slots.
  Near-duplicate (fuzzy) collapse is a non-goal of this slice: it
  can hide a changed version, which is exactly what a temporal
  index must not do silently.

## Synthetic offline experiment

`research/temporal_dedupe_synthetic.py` (gate pre-registered in its
header before the first run; results in
`research/temporal_dedupe_synthetic_results.json`). Planted corpus,
20 seeds x 25 topics = 500 queries: per topic one canonical document
re-ingested 0-9 times over time from rotating sources (some
case variants), 9 distinct relevant documents ranked below the
copies by construction, one-term distractors. No BEIR set was
touched; NFCorpus/FiQA/ArguAna were not reused.

| metric | baseline | temporal dedupe |
|---|---|---|
| unique-relevant recall@10 | 0.5598 | 1.0000 |
| copy-recall@10 (harm arm) | 0.7227 | 0.7227 |
| duplicate slots in top-10 | — | 0 |
| false collapses | — | 0 |
| representative = newest copy | — | 449/449 |
| median search latency | 0.044 ms | 0.065 ms |

Gate: **PASS** (recall gain >= +0.15, zero duplicate slots, zero
false collapses, newest representative 100%, default unchanged).

Honest limits: the corpus is planted so copies outrank distinct
documents; recall@10 = 1.0 proves the mechanism, not real-corpus
quality. The harm arm ties here only because distinct relevant
documents fill every freed slot; under a qrels convention that
judges each copy separately relevant *and* with no distinct
documents below, dedupe returns one hit where the baseline returns
up to `limit` copy hits — that tradeoff is real and is what a
real-corpus gate must judge. Latency is measured on ~600-entry
synthetic indexes; grouping scans the full ranked candidate list,
so cost grows with candidate count, not with `limit`.

## Promotion gate (not met, not claimed)

Default stays `dedupe="none"`. Promoting requires a pre-registered
one-shot on an untouched real corpus with duplicate-bearing qrels
declared in advance (unique-relevant metrics primary, copy-recall
reported), plus maintainer decision. The spent NFCorpus sets and
the FiQA/ArguAna one-shot must not be reused for this.
