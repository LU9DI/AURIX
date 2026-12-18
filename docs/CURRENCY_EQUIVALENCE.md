# PT-BR currency (BRL) equivalence — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Gap

Tokenisation splits on `$`, `.` and `,`, so `R$ 1.500,00
multa` indexes as `r 1 500 00 multa`, while `1500 reais
multa` and `1,5 mil reais multa` share only the context
term. Either direction can empty the AND set; the relaxed
fallback then ranks by context alone. Numeric equivalence
is bare integers, percent/fraction/unit/ordinal/date/
identifier slices refuse or never read a money amount, and
no queued local slice (date, identifier, query cap/guard,
unit conversion, roman, compound, ordinal, informal
abbreviations, percent, fraction, AZTI fault) covers BRL
amounts. Verified by grep over repo + local queue
2026-12-18: no currency/monetary/centavos module.

## Mechanism

`aurix/currency_equivalence.py`, opt-in wrapper
`search_currency_equivalence`. A money unit in the query
is parsed to an exact centavos integer and rewritten to
equivalent index-token forms of the same amount:
`R$ 1.500,00` <-> `r 1500 00` <-> `1500 00` <-> `1 500 00`
<-> `1500 reais` <-> `1 500 reais` <-> `r 1500` <->
`1 5 mil reais`; `0,50` reais <-> `50 centavos`. Scale
words `mil` / `milhao` / `milhoes` with one decimal digit
(`1,5 mil reais`). Rescue is additive only when the
working AND query is empty, capped at floor(limit*3/10)
fresh hits interleaved after baseline, each annotated
`currency_equivalence=True` + `transformed_query`.
At most 2 units and 16 rewrites per query.

## Guards (refuse whole query, baseline untouched)

- Foreign/other currency markers (`US$`, bare `$`, `€`,
  `dolares`, `euros`) — BRL only, no FX conversion.
- Negative amounts, percent literals.
- Ambiguous decimals: decimal part other than exactly 2
  digits (1 digit only with a scale word); `1,500 reais`
  refused, never guessed as thousands or decimal.
- Invalid thousands grouping (`1.50,00`), leading-zero
  codes (`01.500,00`), zero amount, amount above
  R$ 9.999.999,99.
- Bare numbers without a currency marker are not units
  (numeric equivalence owns them); bare `real`/`reais`
  without a preceding amount is not a unit (`tempo real`).

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/currency_equivalence.py`, new
deterministic synthetic data, hardcoded amounts (not the
module's table). Arms: `formatted_query` (query
`R$ 1.500,00 <ctx>`, doc `1500 reais <ctx>`),
`word_query` (query `1500 reais <ctx>`, doc
`R$ 1.500,00 <ctx>`), `scale_query` (query
`1,5 mil reais <ctx>`, doc `R$ 1.500,00 <ctx>`),
20 cases each; controls `correct` / `nonsense` / `guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_currency_equivalence.py`
