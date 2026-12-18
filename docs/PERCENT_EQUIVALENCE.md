# Percent equivalence (opt-in/shadow) — pre-registered gate

Status: LOCAL ONLY, not published, not wired into
`ContentIndex.search`. Default behaviour byte-identical.
Promotion requires a real consenting corpus + Lucas's
decision. Synthetic evidence measures the mechanism only;
spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD samples) are
never reused for tuning.

## Gap

Tokenisation drops `%`, so `50% desconto` indexes as
`50 desconto`, while `cinquenta por cento de desconto`
carries no digit token and `50 por cento desconto`
carries `por`/`cento` tokens the symbol form lacks.
Either direction can empty the AND set and the relaxed
fallback ranks by the context term alone, burying the
document with the exact percentage. Numeric equivalence
covers bare values (`2` <-> `dois`, `1.000` <-> `1000`)
but has no percent unit: it never removes/adds
`por cento`, never reads the raw `%`, and has no compound
number words (`vinte e cinco` = 25).

## Design (opt-in only)

`aurix/percent_equivalence.py::search_percent_equivalence`
mirrors the numeric-equivalence contract:

1. A query whose AND set is non-empty is returned
   untouched (annotated `percent_equivalence=False`).
2. Only a percent unit transforms, to equivalent forms of
   the SAME integer percentage (0..999, no leading zero):
   symbol tokens (`50`, from raw `50%`), digit spelled
   (`50 por cento`, `50 porcento`), word spelled
   (`cinquenta por cento`, compounds `vinte e cinco por
   cento` for 21..99, `um por cento` = 1 only in percent
   context, `zero por cento` = 0, `cem por cento` = 100).
3. Guards: decimal percent (`2,5%`, `2,5 por cento`) is
   refused (fraction/decimal equivalence is out of scope);
   leading-zero codes refused; `por cento` with no number
   refused; `metade`/`0,5` = 50% refused as ambiguous.
   At most 20 query terms, 2 percent units, 16 rewrites.
4. Rescue hits must AND-match a rewritten query whose
   tokens are all in vocabulary. Empty baseline: rescue
   fills. Non-empty relaxed baseline: additive only,
   at most `floor(limit*3/10)` slots intercalated B,B,R.

Known limitation: the symbol form is a bare digit token,
so `50 desconto` can also match a document where 50 is a
count, not a percentage; hits are annotated and capped,
and a working AND query is never rewritten.

## Gate (frozen BEFORE first execution)

Synthetic fixture (`aurix/evaluation/percent_equivalence.py`,
deterministic, generated in-code; 30 exact-context
repeaters per context bury each target under the relaxed
baseline):

- word_query (20): doc `50% desconto`, query
  `cinquenta por cento desconto` (values 5..100 step 5).
- symbol_query (20): doc `cinquenta por cento juros`,
  query `50% juros`.
- spelled_query (20): doc `50% taxa`, query
  `50 por cento taxa`.
- correct (20): symbol query verbatim vs symbol doc —
  identical to baseline.
- nonsense (20): invented `9xx% desconto` — identical,
  zero rescued.
- guard (12): leading-zero / decimal / numberless
  `por cento` — identical, never transformed.

PASS requires, per rescue arm: target Recall@10 delta
>= +0.50 vs relaxed baseline, one-sided paired sign test
p < 0.01, zero baseline-only cases; correct/nonsense/
guard byte-identical to baseline (modulo annotations);
rescue p95 < 80 ms/query. Any failure is reported as
FAIL, not tuned away on this fixture.
