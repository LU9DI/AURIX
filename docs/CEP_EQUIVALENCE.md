# PT-BR CEP (postal code) equivalence — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD) untouched.
Format equivalence only: no address lookup, no validation
that a CEP exists or belongs to anyone.

## Gap

Tokenisation splits `01310-100` into `01310 100`, keeps
`01310100` as one token (leading zero significant), and
`cep 01310 100` shares no token sequence with either. Any
direction can empty the AND set; the relaxed fallback then
ranks by context alone. Identifier equivalence is code
concatenation (ASCII letters only), numeric equivalence
refuses leading-zero/long digit terms, phone equivalence
explicitly refuses `cep` context, date/clock/currency/unit
slices never read a CEP. Verified 2026-12-18 by grep over
repo + local queue (`aurix-night*/` manifests, `aurix-*-src`):
no cep/postal equivalence module; queued date, identifier,
query cap/guard, AZTI fault, unit conversion, roman,
compound, ordinal, informal abbreviations, percent,
fraction, currency, clock, phone do not cover it.

## Mechanism

`aurix/cep_equivalence.py`, opt-in wrapper
`search_cep_equivalence`. A CEP unit in the query is parsed
to exact 8 digits and rewritten to equivalent index-token
forms of the same code: `01310-100` <-> `01310 100` <->
`01310100` <-> `cep 01310100` <-> `cep 01310 100`. A
preceding anchor (`cep` / `codigo postal`) is consumed as
part of the unit. Rescue is additive only when the working
AND query is empty, capped at floor(limit*3/10) fresh hits
interleaved after baseline, each annotated
`cep_equivalence=True` + `transformed_query`. At most 2
units and 16 rewrites.

## Guards (refuse whole query, baseline untouched)

- Bare 8 digits and spaced `01310 100` require the anchor:
  without it they are indistinguishable from dates
  (`01012026`), landline subscribers, protocol/order
  numbers, or two unrelated quantities. The hyphenated
  `01310-100` form is CEP-distinctive and needs no anchor.
  Bare/spaced forms are only *generated* when the query
  itself disambiguated intent (hyphen or anchor).
- All-same-digit codes (`00000-000`, `11111111`) refuse:
  never assigned, placeholder territory.
- Context words `cpf`/`cnpj`/`telefone`/`celular`/
  `whatsapp`/`protocolo`/`pedido`/`ddd` refuse the whole
  query (identifier/phone territory, not a CEP equivalence).
- Over-long digit runs and unparsed leftover digit tokens
  of length >= 8 refuse.

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/cep_equivalence.py`, new
deterministic synthetic data, hardcoded CEP table (not the
module's). Arms, 20 cases each: `hyphen_query` (query
`01310-100 endereco`, doc `cep 01310100 endereco`),
`concat_query` (query `cep 01310100 endereco`, doc
`01310-100 endereco`), `spaced_query` (query
`cep 01310 100 endereco`, doc `01310100 endereco`);
controls `correct` / `nonsense` / `guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_cep_equivalence.py`
