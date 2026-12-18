# Calendar-period equivalence (PT-BR) — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD)
untouched. No personal identifier involved.

## Gap

Named PT-BR calendar periods circulate interchangeably with
plain counts: `2 semestres` = `12 meses` = `1 ano`,
`1 trimestre` = `3 meses`, `1 bimestre` = `2 meses`,
`1 quinzena` = `15 dias`, `1 década` = `10 anos`,
`1 século` = `100 anos`, and the singular is often written
`um semestre` / `uma quinzena`. Value and unit tokens both
differ, so the AND set empties against a document in the
other presentation and the relaxed fallback ranks by the
context term alone. Dedupe verified 2026-12-18: grep over
the clean `8dc1ad9` (#187) repo, `aurix-night*/MANIFEST*.md`
(nights 3,5,6,8-17) and the queued unit-conversion slice
found no semestre/trimestre/bimestre/quinzena/década/século
module. That unit slice covers length/mass/volume and
hora/minuto/segundo/dia/semana only — mês/ano and the named
periods are absent from its table (a month is not a fixed
number of days, so no cross-family conversion is attempted
here either). Numeric equivalence (#185) rewrites the same
value in the same (absent) unit and never rescales by
period. Date equivalence is calendar dates, not durations.

## Mechanism

`aurix/calendar_period_equivalence.py`, opt-in wrapper
`search_calendar_period_equivalence`. Two exact families,
never converted into each other (month length varies):

- months: `mes(es)`=1, `bimestre(s)`=2, `trimestre(s)`=3,
  `semestre(s)`=6, `ano(s)`=12, `decada(s)`=120,
  `seculo(s)`=1200;
- days: `dia(s)`=1, `quinzena(s)`=15 (conventional
  15-day quinzena, declared, not "half of a month").

A unit is an integer value (or gender-agreeing `um`/`uma`
for 1) plus a period word. Equivalent index-token forms are
generated for every unit of the same family whose value is
an exact integer, with correct singular/plural. The
`um`/`uma` spelling is parsed query-side only and never
generated: as an AND form it matches any document carrying
the common article plus the period word and floods the
capped rescue slots (caught by the unit tests after the
first gate run; gate criteria and fixture unchanged). Rescue is additive
only when the working AND query is empty, capped at
floor(limit*3/10) fresh hits interleaved after baseline,
each annotated `calendar_period_equivalence=True` +
`transformed_query`. At most 2 units and 48 rewrites.
Stated limitations: word values above 1 (`dois semestres`),
fractions (`meio semestre`, `1,5 semestre`) and attached
forms (`6meses`) are not parsed, and a document writing
only `uma quinzena` (no digit) is not rescued; `semana` is left to the
queued unit slice; no mês<->dia conversion is ever made.

## Guards (refuse whole query, baseline untouched)

- A period word not consumed by a valid unit refuses:
  bare `semestre`, `meio semestre`, `década de 80`,
  `século XXI`, `ano novo`, `bom dia` — these are other
  senses (ordinal/era/greeting), never durations.
- Zero, leading-zero codes (`06 meses`), decimal or
  thousands literals (`1,5 semestre`, `1.000 meses`),
  ranges (`6-12 meses`), `menos` (negative), and
  gender disagreement (`uma semestre`) refuse.
- Canonical caps refuse: > 12000 months (10 séculos) or
  > 3650 days; nothing is rounded or corrected.

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/calendar_period_equivalence.py`,
new deterministic synthetic data. Shared context per arm
(`curso`/`oficina`/`ferias`) with repeater documents
matching context and every period word, so partial match
cannot identify targets. Arms, 20 cases each:
`semestre_query` (query `<N> semestres curso`, doc
`<6N> meses curso`, N=2..21), `meses_query` (query
`<6N> meses oficina`, doc `<N> semestres oficina`,
N=22..41), `quinzena_query` (query `<15N> dias ferias`,
doc `<N> quinzenas ferias`, N=2..21); controls
`correct` / `nonsense` / `guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_calendar_period_equivalence.py`
