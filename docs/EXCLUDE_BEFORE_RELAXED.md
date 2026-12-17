# Exclude-before-relaxed (opt-in) — ArguAna anomaly diagnosis + gate

Date: 2026-12-17. Status: opt-in only; `ContentIndex.search`
without `exclude` and every default are byte-identical. Nothing
is promoted.

## Diagnosis (cause analysis, no spent-set reuse)

The spent FiQA+ArguAna one-shot left an anomaly: ~92% empty on
ArguAna. No ArguAna/FiQA/NFCorpus data is re-run or tuned on
here; the cause is identified from the frozen protocol
(`docs/BEIR_FIQA_ARGUANA_HOLDOUT.md`) plus a synthetic
reproduction:

- ArguAna queries are full arguments (median ~1,077 chars) and
  1,298/1,406 query ids are themselves in the corpus.
- For a long query, the AND intersection is typically exactly
  `{self}` — non-empty, so the relaxed OR fallback (which only
  fires on an empty AND) never runs.
- The BEIR self-exclusion is applied *after* search
  (`aurix/evaluation/beir.py`), removing that sole hit and
  leaving `[]`, even when a counter-argument shares half the
  terms. Synthetic reproduction on main: 30-term self document,
  counter sharing 15 terms, 20 fillers → baseline `[self]`,
  post-hoc exclusion `[]`.

So the empties are an interaction bug between candidate
generation and post-hoc exclusion, not evidence that relaxed
candidates fail on argument text. The one-shot numbers stand
as published (spent; not re-measured).

## Mechanism

`ContentIndex.search(..., exclude=[(source, id), ...])`
(opt-in, default `None`): excluded keys are removed from the
AND candidate set *before* the empty check, so if exclusion
empties the AND set and `candidates="relaxed"`, the existing
OR fallback runs (itself excluding those keys). If other AND
hits remain, they are returned unchanged apart from the
excluded keys — no fallback, no rerank. `candidates="and"`
never falls back. Bounded validation: at most 1,000 pairs of
`(str, str)`, else `ValueError`. Majority-term cap in the
fallback is unchanged (document frequencies still count
excluded documents). Temporal dedupe, ranking and all
defaults are untouched.

## Gate (frozen before first execution)

NEW deterministic synthetic fixture
(`aurix/evaluation/exclude_relaxed.py`); spent sets untouched.
40 self/counter topics (30-term self document as query,
counter sharing 15 terms, 300 fillers): baseline arm = current
procedure (search, then remove self post-hoc); opt-in arm =
`search(query, exclude=[self])`. 20 control queries excluding
an id absent from the results; 20 no-rescue queries whose
self document shares no term with any other document.

Pass requires ALL of:
- counter Recall@10 delta >= +0.50 vs post-hoc baseline;
- one-sided paired sign test p < 0.01, zero baseline-only;
- control arm identical to baseline 20/20;
- no-rescue arm still empty 20/20 (nothing invented);
- p95 latency < 80 ms/query on this fixture.

Reproduce: `python research/retrieval-quality/run_exclude_relaxed.py`.

## Honest limit / promotion gate

Planted self/counter contrast proves the mechanism and
guardrails, not argument-retrieval quality. Using `exclude`
in any future BEIR-style harness, or promoting anything to a
default, needs a one-shot pre-registered gate on an untouched
real consenting corpus plus Lucas's decision — the same gate
as bm25/multi-hop/typo/phrase. Not claimed here.
