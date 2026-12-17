# Typo correction (opt-in, 2026-12-16)

## Problem

All-OOV queries are the measured residual bottleneck of the
active baseline: they return `[]` under every ranking/candidate
mode (14/200 = 7.0% of the NFCorpus holdout, 11/123 = 8.9% of
the reserved confirmation; both spent, see
`docs/BEIR_NFCORPUS_HOLDOUT.md`). `ContentIndex.suggest_terms`
already lists the closest real vocabulary terms but deliberately
never applies them. Multi-hop expansion (#163) does not help
here: with zero query terms in the vocabulary there is no stage-1
hit to bridge from.

## Design

`aurix.typo_search.search_typo_corrected(index, query)` — opt-in
wrapper only; `ContentIndex.search` and every default are
byte-identical, and nothing is promoted.

- **Baseline first.** A non-empty baseline result is returned
  untouched (`typo_corrected=False`); a working query is never
  rewritten.
- **Empty-only rescue.** Only an empty baseline may be corrected,
  using `suggest_terms` (real vocabulary only, bounded
  Levenshtein: distance 1 up to 4 chars, else 2).
- **No guessing.** A term is corrected only when exactly one
  vocabulary term sits at the minimal distance. An ambiguous
  typo (equally close to two real terms) is left alone.
- **Auditability.** Rescued hits carry `typo_corrected=True`,
  the `corrections` mapping and the `corrected_query`. No
  correction, or a still-empty corrected search, returns `[]`.

## Pre-registered synthetic experiment

`aurix/evaluation/typo.py`, reproduced by
`python research/retrieval-quality/run_typo.py`. NEW synthetic
data (60 topics + 300 fillers); the spent NFCorpus/FiQA/ArguAna
sets are not touched, reused or tuned on. Arms: 40 one-edit typo
queries (all-OOV, baseline empty by construction), 20 correct
queries (no-regression arm), 20 nonsense queries (harm arm).

Gate frozen before the first execution, asserted in
`tests/test_typo_search.py` (CI green = gate evidence):

- typo-arm target Recall@10 delta >= +0.50 vs relaxed baseline;
- one-sided paired sign test p < 0.01, no baseline-only case;
- correct arm identical to baseline 20/20, uncorrected;
- nonsense arm rescued 0/20;
- corrected-search p95 latency < 80 ms/query on this fixture.

Honest limits: planted one-edit typos of unique key terms prove
the mechanism and its guardrails, not real-query quality --
real typos are often ambiguous, morphological, or in only one
term of a multi-term query (where relaxed already returns
something and this wrapper correctly does nothing). Efficacy on
real queries can only be measured on a new, pre-registered
corpus; the spent BEIR sets must not be reused for it.

## Promotion gate (not met, not claimed)

Default stays uncorrected. Promoting requires a pre-registered
one-shot on an untouched real corpus with typo-bearing queries
declared in advance (false-correction rate reported), plus
Lucas's decision -- the same gate as bm25 and multi-hop.
