# Corpus-learned acronym expansion rescue (opt-in, 2026-12-17)

## Problem

A document defines `Instituto Nacional do Seguro Social
(INSS)`; another document, or the query, uses only the acronym
or only the expanded form. The AND set empties, the relaxed
fallback ranks by the remaining context term alone, and the
exact document can fall out of the top-k. Dedupe: typo rescue
is edit distance, PT morphology (#184) is inflection, numeric
equivalence (#185) is values, fault injection (#186, open) is
failure behaviour; `acronym`/`sigla`/`abbreviation` had no
occurrence in `aurix/`, `docs/` or `tests/` on main
(`3f310a4`, #185) when checked live on 2026-12-17.

## Design

`aurix.acronym_expansion.search_acronym_expansion(index,
query)` -- opt-in wrapper only; `ContentIndex.search` and every
default are byte-identical, nothing is promoted.

- **No external dictionary.** Definitions are learned per call
  from the indexed entries themselves: `Expansion Words (ACR)`
  or `ACR (Expansion Words)`, acronym 2..10 letters, raw form
  not lowercase, content-word initials exactly the acronym
  letters (PT stopwords `de/do/da/e/...` may sit between
  content words). Scan bounded: 60k chars/entry, 4M total,
  canonical entry order.
- **Working query untouched.** A non-empty AND set returns the
  baseline annotated; a working query is never rewritten.
- **Ambiguity = no rescue.** An acronym declared with two
  different expansions is never expanded; an expansion claimed
  by two acronyms is never contracted.
- **Both directions.** Query acronym -> expansion tokens;
  contiguous expanded phrase in the query (stopwords present
  or omitted) -> acronym token. Transformed query must
  AND-match with every token in vocabulary.
- **Additive only.** Empty baseline: transformed AND hits are
  the rescue. Non-empty relaxed baseline: at most
  `floor(limit * 3 / 10)` rescued slots intercalated B,B,R,
  baseline keeps majority slots and order. Rescued hits carry
  `acronym_expansion=True` and the `transformed_query` for
  audit. Bounded: 20 query terms, 3 acronym units, 16
  transformed queries.
- **Limitation.** AND has no adjacency, so expansion tokens
  scattered in one document can false-rescue; annotation plus
  the slot cap bound the harm, and promotion would need to
  measure it on a real corpus. Definitions past the scan caps
  are not learned.

## Pre-registered synthetic experiment

`aurix/evaluation/acronym_expansion.py`, reproduced by
`python research/retrieval-quality/run_acronym_expansion.py`.
NEW synthetic data (20 acronym-query + 20 expansion-query
targets, 30 context repeaters per context, 10 ambiguous
acronyms); the spent NFCorpus/FiQA/ArguAna/SQuAD sets are not
touched, reused or tuned on. Arms: acronym (defining doc
declares the acronym, target carries only the expansion +
context, query uses acronym + context), expansion (target
carries only acronym + context, query uses the expanded phrase
+ context), correct (expanded phrase verbatim against the
acronym arm targets -- AND non-empty, identical), ambiguous
(acronym declared with two expansions -- identical, zero
rescued), nonsense (invented acronym + real context --
identical).

Gate frozen BEFORE first execution: acronym/expansion target
Recall@10 delta >= +0.50 vs the relaxed baseline, one-sided
paired sign test p < 0.01 per arm, no baseline-only case in
any rescue arm, correct/ambiguous/nonsense identical to
baseline, rescue p95 latency < 80 ms/query on this fixture.
Synthetic evidence measures the mechanism only; promotion to
default needs a pre-registered gate on a real consenting
corpus and Lucas's decision, exactly like
bm25/typo/morphology/numeric. No promotion is proposed here.
