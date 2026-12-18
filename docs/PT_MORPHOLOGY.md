# PT-BR morphology rescue (opt-in, 2026-12-17)

## Problem

Accent/case folding already exists (`_tokens`: NFKD, strip
combining marks, lower; docs/PT_DETERMINISM.md), so
`configuracao` finds `configuração`. Inflection does not fold:
`navegando configurações` against a document saying `navegar
configuração` is all-OOV and returns `[]` under the active
current+relaxed baseline. Typo rescue (#164,
docs/TYPO_CORRECTION.md) cannot fire: each flexed term is edit
distance > 2 from the document form, and its policy is
empty-baseline only. The second failure is worse: one exact
term plus one flexed term (`registro navegando`) empties the
AND set, the relaxed fallback ranks by the exact term alone,
and the document carrying both concepts can fall out of the
top-k under repeaters of the exact term -- baseline non-empty,
so no existing rescue applies. English `stem_lite`
(evaluation/ranking_alternatives) is measurement-only, never
served, and does not cover PT plural/gender/verb inflection.
Stopword/phrase/proximity/MMR/supplement/multi-hop opt-ins do
not address inflection either.

## Design

`aurix.pt_morphology.search_pt_morphology(index, query)` --
opt-in wrapper only; `ContentIndex.search` and every default
are byte-identical, and nothing is promoted.

- **Working query untouched.** A non-empty AND set returns the
  baseline annotated; a term already in the vocabulary is
  never transformed, so the exact lexeme wins (`seguro` the
  noun is not conflated with `segura`).
- **Variants from rules, filtered by real vocabulary.** Only
  OOV terms generate candidates (plural irregular/regular,
  gender, gerund/participle/past/conditional -> infinitive,
  infinitive -> conjugated/nominalised, `-ação`/`-atura` ->
  infinitive, `-mente`, diminutive; both directions, at most
  24 per term, at most 20 query terms). A candidate is used
  only when it exists in the index and exactly one candidate
  exists: `seguras` with both `segura` and `seguro` indexed
  is ambiguity and is left alone, never guessed.
- **Transformed AND must be non-empty.** Empty baseline: the
  transformed hits are the rescue. Non-empty relaxed
  baseline: rescue hits are additive only -- at most
  `floor(limit * 3 / 10)` slots intercalated B,B,R, baseline
  keeps the majority of slots and its relative order (the
  substitution regression measured in
  docs/STOPWORD_ADDITIVE_AZTI20.md is not repeated).
  Rescued hits carry `pt_morphology=True`, the
  `morphology_map` and the `transformed_query` for audit.

## Pre-registered synthetic experiment

`aurix/evaluation/pt_morphology.py`, reproduced by
`python research/retrieval-quality/run_pt_morphology.py`. NEW
synthetic data (40 infinitive+singular targets, 300 fillers,
30 exact-term repeaters, 10 gender-ambiguous pairs); the spent
NFCorpus/FiQA/ArguAna sets are not touched, reused or tuned
on. Arms: 40 gerund+plural queries (all-OOV, baseline empty
by construction), 20 exact+gerund queries (relaxed baseline
buries the target under repeaters), 20 correct queries
(no-regression), 20 nonsense queries (harm), 10 ambiguous
gender queries (collision).

Gate frozen before the first execution, asserted in
`tests/test_pt_morphology.py` (CI green = gate evidence):

- morph-arm and partial-arm target Recall@10 delta >= +0.50
  vs relaxed baseline, no baseline-only case in either arm;
- one-sided paired sign test p < 0.01 on the morph arm;
- correct arm identical to baseline 20/20, untransformed;
- nonsense arm rescued 0/20; ambiguous arm identical 10/10;
- rescue p95 latency < 80 ms/query on this fixture.

Honest limits: planted regular inflection proves the mechanism
and its guardrails, not real-query quality -- irregular verbs
(`foi`, `trouxe`), clitics, and derivational families beyond
the declared suffixes are missed, and a unique in-vocabulary
variant can still be the wrong lexeme in real text (the
ambiguity guard only fires when both variants are indexed).
Efficacy on real PT queries can only be measured on a new,
pre-registered corpus; the spent BEIR sets must not be reused
for it. The harness is corpus-agnostic (same arms/gate shape
as typo/stopword), so it can be re-pointed at the consented
real corpus of docs/REAL_CORPUS_PROMOTION_SPEC.md unchanged.

## Promotion gate (not met, not claimed)

Default stays untransformed. Promoting requires a
pre-registered one-shot on an untouched, consented real PT
corpus with inflection-bearing queries declared in advance
(false-transform rate reported), plus Lucas's decision -- the
same gate as bm25, typo and multi-hop.
