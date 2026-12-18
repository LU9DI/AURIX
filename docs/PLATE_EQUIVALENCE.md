# PT-BR vehicle plate equivalence — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts untouched. Format equivalence only:
no registry lookup, no validation that a plate exists or
belongs to anyone; synthetic plates in fixtures only.

## Gap

Brazilian plates exist in two formats for the same vehicle:
legacy `ABC-1234` (LLLNNNN) and Mercosul `ABC1C34`
(LLLNLNN), related by the official deterministic conversion
(second digit 0-9 -> A-J). Tokenisation splits `ABC-1234`
into `abc 1234`, keeps `ABC1234`/`ABC1C34` as single
tokens, and no form shares tokens with the converted form,
so either direction can empty the AND set; the relaxed
fallback then ranks by context alone. Identifier slice is
letters-only code concatenation, numeric refuses long
digit terms, date/clock/currency/unit/phone/CEP slices
never read a plate. Verified 2026-12-18 by grep over repo
+ local queue (`aurix-night*/` manifests, `aurix-*-src`):
no placa/mercosul equivalence module; queued date,
identifier, query cap/guard, AZTI fault, unit, roman,
compound, ordinal, informal abbreviations, percent,
fraction, currency, clock, phone, CEP do not cover it.

## Mechanism

`aurix/plate_equivalence.py`, opt-in wrapper
`search_plate_equivalence`. A plate unit is parsed to a
canonical (letters, digit, converted char, last two
digits) and rewritten to equivalent index-token forms:
`ABC-1234` <-> `ABC 1234` <-> `ABC1234` <-> `ABC1C34`
<-> `ABC 1C34`, with optional consumed anchor `placa`.
Mercosul plates whose 5th character is K-Z have no legacy
equivalent (never issued in legacy format); only their
format variants are generated. Rescue is additive only
when the working AND query is empty, capped at
floor(limit*3/10) fresh hits interleaved after baseline,
each annotated `plate_equivalence=True` +
`transformed_query`. At most 2 units and 16 rewrites.

Known ambiguity, stated plainly: a native Mercosul plate
with A-J in the 5th position is format-identical to a
converted legacy plate; the mapping is the official
conversion, but equivalence of strings does not prove
same vehicle. That is why this stays opt-in/shadow with
annotated hits, never default.

## Guards (refuse whole query, baseline untouched)

- Context words `cpf`/`cnpj`/`cep`/`telefone`/`celular`/
  `whatsapp`/`protocolo`/`pedido`/`chassi`/`renavam`
  refuse (other-identifier territory).
- Placeholder plates refuse: repeated letters with
  repeated/sequential digits (`AAA0000`, `ABC1234` and
  its conversion `ABC1C34`).
- Malformed/over-long alphanumeric leftovers shaped like
  a plate attempt (3 letters + 4-5 alphanumerics not
  matching either format) refuse.
- Bare legacy/Mercosul forms need no anchor: the
  LLLNNNN / LLLNLNN shapes are plate-distinctive.

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/plate_equivalence.py`, new
deterministic synthetic data, hardcoded plate table with
its own conversion arithmetic (not the module's). Arms,
20 cases each: `legacy_query` (query `XYZ-1234`-style
legacy hyphenated, doc Mercosul concat), `mercosul_query`
(query Mercosul, doc legacy hyphenated), `spaced_query`
(query `placa XYZ 1234`, doc Mercosul concat); controls
`correct` / `nonsense` / `guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_plate_equivalence.py`
