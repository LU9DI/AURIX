# Fraction equivalence (opt-in/shadow) — pre-registered gate

Status: LOCAL ONLY, not published, not wired into
`ContentIndex.search`. Default behaviour byte-identical.
Promotion requires a real consenting corpus + Lucas's
decision. Synthetic evidence measures the mechanism only;
spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD samples) are
never reused for tuning.

## Gap

Tokenisation splits on `/` and `,`, so `1/2 desconto`
indexes as `1 2 desconto` and `0,5 desconto` as
`0 5 desconto`, while `metade desconto` / `três quartos
desconto` carry no digit token. Either direction can
empty the AND set and the relaxed fallback ranks by the
context term alone, burying the document with the exact
fraction. No queued/merged slice covers this: numeric
equivalence is integer values (decimals refused), percent
equivalence explicitly refuses `metade`/`0,5` and decimal
percent as out of scope, unit conversion is physical
units, ordinal is `1º`/`primeiro`. This slice is that
deferred fraction/decimal equivalence, proper fractions
only.

## Design (opt-in only)

`aurix/fraction_equivalence.py::search_fraction_equivalence`
mirrors the numeric/percent contract:

1. A query whose AND set is non-empty is returned
   untouched (annotated `fraction_equivalence=False`).
2. Only a proper-fraction unit transforms, to equivalent
   forms of the SAME rational value (numerator <
   denominator, denominator 2..10): symbol tokens
   (`1 2`, from raw `1/2`, plus unreduced multiples with
   denominator <= 10, e.g. `2 4`), PT-BR word form
   (`metade` = 1/2 only; `um terço`, `dois terços`,
   `três quartos`, `um quinto` .. `nove décimos`;
   digit numerator `3 quartos` also read), and exact
   decimal tokens when the value has an exact decimal
   with <= 2 places (`0 5`/`0 50` = 1/2, `0 25` = 1/4,
   `0 75` = 3/4, `0 2` = 1/5, `0 1` = 1/10).
3. Guards refuse: improper/zero fractions (`3/2`, `0/2`),
   denominator 0/1 or > 10 (`1/0`, `1/11`), leading-zero
   codes (`01/2`), percent (`50%`, other slice), decimals
   with no exact table value or value >= 1 (`0,33`,
   `2,5`), bare `meio`/`um meio` (ambiguous: meio
   ambiente), denominator word with no numerator
   (`quarto desconto` = a room). At most 20 query terms,
   2 fraction units, 16 rewrites.
4. Rescue hits must AND-match a rewritten query whose
   tokens are all in vocabulary. Empty baseline: rescue
   fills. Non-empty relaxed baseline: additive only,
   at most `floor(limit*3/10)` slots intercalated B,B,R.

Known limitations: AND has no adjacency, so symbol
tokens `1 2` can false-rescue a document where 1 and 2
are unrelated counts, `1/2` can be a date, and
`um quarto` can be a room; hits are annotated and
capped, and a working AND query is never rewritten.

## Gate (frozen BEFORE first execution)

Synthetic fixture (`aurix/evaluation/fraction_equivalence.py`,
deterministic, generated in-code; 30 exact-context
repeaters per context bury each target under the relaxed
baseline):

- word_query (20): doc `1/2 desconto`, query
  `metade desconto` (20 proper fractions, denominators
  2..9, word forms hardcoded in the fixture).
- symbol_query (20): doc `metade juros`, query
  `1/2 juros`.
- decimal_query (20): doc `1/2 taxa` / `1/2 multa`,
  query `0,5 taxa` / `0,5 multa` (10 exact-decimal
  values x 2 contexts).
- correct (20): symbol query verbatim vs symbol doc —
  identical to baseline.
- nonsense (20): in-scope fractions absent from the
  corpus (`4/7 desconto`, ...) — identical, zero rescued.
- guard (12): improper/zero/leading-zero/percent/
  non-exact-decimal/`meio`/bare-denominator — identical,
  never transformed.

PASS requires, per rescue arm: target Recall@10 delta
>= +0.50 vs relaxed baseline, one-sided paired sign test
p < 0.01, zero baseline-only cases; correct/nonsense/
guard byte-identical to baseline (modulo annotations);
rescue p95 < 80 ms/query. Any failure is reported as
FAIL, not tuned away on this fixture.
