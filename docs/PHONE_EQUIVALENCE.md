# PT-BR phone-number equivalence — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Gap

Tokenisation splits `(11) 98765-4321` into `11 98765 4321`,
keeps `11987654321` and `5511987654321` as single tokens,
and `+55 11 9 8765 4321` shares no token sequence with
either. Any direction can empty the AND set; the relaxed
fallback then ranks by context alone. Identifier equivalence
is code concatenation (ASCII letters only), numeric
equivalence refuses digit terms over 9 digits as
identifiers, date/clock/currency/unit slices never read a
phone number. Verified 2026-12-18 by grep over repo + local
queue (`aurix-night*/` manifests, `aurix-*-src`): no
phone/telefone/DDD equivalence module; queued date,
identifier, query cap/guard, AZTI fault, unit conversion,
roman, compound, ordinal, informal abbreviations, percent,
fraction, currency, clock do not cover it.

## Mechanism

`aurix/phone_equivalence.py`, opt-in wrapper
`search_phone_equivalence`. A phone unit in the query is
parsed to exact (DDD, subscriber) and rewritten to
equivalent index-token forms of the same number:
`(11) 98765-4321` <-> `11 987654321` <-> `11 9 8765 4321`
<-> `11987654321` <-> `55 11 98765 4321` <->
`5511987654321`; landline `(11) 3456-7890` <-> `1134567890`.
A preceding anchor (`telefone`/`celular`/`whatsapp`/`fone`/
`contato`/`ddd`) is consumed as part of the unit. Rescue is
additive only when the working AND query is empty, capped
at floor(limit*3/10) fresh hits interleaved after baseline,
each annotated `phone_equivalence=True` +
`transformed_query`. At most 2 units and 16 rewrites.

## Guards (refuse whole query, baseline untouched)

- DDD must be a real assigned Brazilian area code (exact
  set); subscriber must be mobile (9 digits starting 9) or
  landline (8 digits starting 2-5). Anything else refuses.
- Bare concatenated 10/11 digits without an anchor word is
  refused: indistinguishable from CPF/other identifiers.
  The bare form is only *generated* when the query itself
  disambiguated intent (formatting, +55, or anchor).
- Foreign country code (`+54 ...`), 0800/0300-style service
  numbers, incomplete numbers, over-long digit runs refuse.
- Context words `cpf`/`cnpj`/`cep`/`protocolo`/`pedido`/
  `ramal`/`extensao` refuse the whole query (identifier or
  extension territory, not a plain phone equivalence).
- Unparsed leftover digit token of length >= 10 refuses.

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/phone_equivalence.py`, new
deterministic synthetic data, hardcoded DDD/number table
(not the module's). Arms, 20 cases each: `formatted_query`
(query `(DDD) 9XXXX-XXXX contato`, doc `55DDD9XXXXXXXX
contato`), `concat_query` (query `telefone DDD9XXXXXXXX
contato`, doc `(DDD) 9XXXX-XXXX contato`), `intl_query`
(query `+55 DDD 9XXXX-XXXX contato`, doc `DDD 9 XXXX XXXX
contato`); controls `correct` / `nonsense` / `guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_phone_equivalence.py`
