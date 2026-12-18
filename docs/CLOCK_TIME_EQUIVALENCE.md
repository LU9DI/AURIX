# PT-BR clock-time equivalence — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Gap

Tokenisation keeps `14h30` as one token, splits `14:30`
into `14 30`, and `14 horas e 30 minutos` / `2h30 da tarde`
share no time token with either. Any direction can empty
the AND set; the relaxed fallback then ranks by context
alone. Date equivalence is calendar forms, numeric is bare
integers, unit conversion is physical units, identifier is
code concatenation — none reads a clock time. Verified
2026-12-18 by grep over repo + local queue (`aurix-night*/`
manifests, `aurix-*-src`): no clock/horario/time-equivalence
module; queued date, identifier, query cap/guard, unit
conversion, roman, compound, ordinal, informal
abbreviations, percent, fraction, currency do not cover it.

## Mechanism

`aurix/clock_time_equivalence.py`, opt-in wrapper
`search_clock_time_equivalence`. A clock unit in the query
is parsed to exact minutes since midnight and rewritten to
equivalent index-token forms of the same time:
`14h30` <-> `14 30` <-> `14 horas e 30 minutos` <->
`2h30 da tarde` <-> `2 30 pm`; `14h` <-> `14 horas` <->
`14 00`; `meio-dia` <-> `12h`; `meia-noite` <-> `0h`.
A preceding anchor (`as`/`ao`) and a period phrase
(`da tarde`/`da noite`/`da manha`, `am`/`pm`) are consumed
as part of the unit, so rewrites carry no anchor token.
Rescue is additive only when the working AND query is
empty, capped at floor(limit*3/10) fresh hits interleaved
after baseline, each annotated
`clock_time_equivalence=True` + `transformed_query`.
At most 2 units and 16 rewrites per query.

## Guards (refuse whole query, baseline untouched)

- Invalid clock values: hour > 23, minute > 59, seconds
  form (`14:30:15`), negative, dot form (`14.30` is not a
  unit; decimal/ratio territory).
- Period phrase with a 24h hour (`13h30 da tarde`), or
  `12h.. da manha`/`da noite` (ambiguous), refused.
- Duration context: unit preceded by `durante`/`por`/`ha`/
  `faz`/`duracao`, or followed by `de ...` (`2 horas de
  espera`, `2h30 de voo`) — duration, not clock time.
- Spelled `H horas` with H <= 12 and no anchor/period is
  refused (duration-ambiguous); `as 2 horas` is accepted.
- Score/verse context words (`placar`, `capitulo`,
  `versiculo`) refuse the whole query.
- Bare `meio dia`/`meia noite` without hyphen or anchor
  are not units. Bare numbers are not units.

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/clock_time_equivalence.py`, new
deterministic synthetic data, hardcoded times (not the
module's table). Arms: `colon_query` (query `14:30 <ctx>`,
doc `14h30 <ctx>`), `word_query` (query
`14 horas e 30 minutos <ctx>`, doc `14h30 <ctx>`),
`period_query` (query `2h30 da tarde <ctx>`, doc
`14h30 <ctx>`), 20 cases each; controls `correct` /
`nonsense` / `guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_clock_time_equivalence.py`
