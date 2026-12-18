# PT-BR numeric equivalence rescue (opt-in, 2026-12-17)

## Problem

Tokenisation splits on punctuation, so `1.000 reais` is
indexed as `1` + `000`, and `1 mil reais` / `dois mil` /
`duas parcelas` carry no digit token. A query saying `1000
reais` or `2 parcelas` empties the AND set; the relaxed
fallback ranks by the non-numeric term alone and the
document carrying the exact value can fall out of the top-k
under context repeaters, with a non-empty baseline so no
empty-baseline rescue fires. Dedupe: typo rescue is edit
distance, PT morphology (#184) is inflection, stopword /
phrase / proximity / MMR / supplement / multi-hop do not
address value equivalence, and the number-word list in
`host.py` serves only revocation comparison, never
retrieval.

## Design

`aurix.numeric_equivalence.search_numeric_equivalence(
index, query)` -- opt-in wrapper only; `ContentIndex.search`
and every default are byte-identical, nothing is promoted.

- **Working query untouched.** A non-empty AND set returns
  the baseline annotated.
- **Same value only, declared PT-BR convention.** `.`
  groups thousands, `mil`/`milhao(s)` scale, number words
  2..100: `1000` <-> `1 000` <-> `1 mil`; `2 mil` / `dois
  mil` <-> `2000` <-> `2 000`; `2` <-> `dois`/`duas`. An
  in-vocabulary numeric term may still transform (the value
  is exact; no lexeme is conflated), protected by the
  additive budget. Several equivalent forms in the
  vocabulary are not ambiguity -- same value -- so their
  AND hits are unioned; a form with any OOV token is
  skipped without searching.
- **Guards.** Leading-zero terms (`007`) are codes, never
  values; `um`/`uma` are articles; decimal/version literals
  (`1,5`, `1.5`) and digit terms over 9 digits are refused.
- **Additive only.** Empty baseline: transformed AND hits
  are the rescue. Non-empty relaxed baseline: at most
  `floor(limit * 3 / 10)` rescued slots intercalated B,B,R,
  baseline keeps majority slots and order (the substitution
  regression in docs/STOPWORD_ADDITIVE_AZTI20.md is not
  repeated). Rescued hits carry `numeric_equivalence=True`
  and the `transformed_query` for audit. Bounded: 20 query
  terms, 3 numeric units, 16 transformed queries.
- **Limitation.** AND has no adjacency, so `1` and `000` in
  unrelated positions can false-rescue; annotation plus the
  slot cap bound the harm, and promotion would need to
  measure it on a real corpus.

## Pre-registered synthetic experiment

`aurix/evaluation/numeric_equivalence.py`, reproduced by
`python research/retrieval-quality/run_numeric_equivalence.py`.
NEW synthetic data (20 grouped + 20 scale + 20 word targets,
300 fillers, 30 context repeaters per context); the spent
NFCorpus/FiQA/ArguAna/SQuAD sets are not touched, reused or
tuned on. Arms: grouped (`11.000 reais` doc, `11000 reais`
query), scale (`21 mil creditos`, `21000 creditos`), word
(`duas parcelas`, `2 parcelas`), correct (grouped literal
verbatim), nonsense (invented value + real context), guard
(leading-zero codes).

Gate frozen BEFORE first execution: grouped/scale/word
target Recall@10 delta >= +0.50 vs the relaxed baseline,
one-sided paired sign test p < 0.01 per arm, no
baseline-only case in any rescue arm, correct/nonsense/
guard identical to baseline, rescue p95 latency < 80
ms/query on this fixture. Synthetic evidence measures the
mechanism only; promotion to default needs a pre-registered
gate on a real consenting corpus and Lucas's decision,
exactly like bm25/typo/morphology. No promotion is proposed
here.
