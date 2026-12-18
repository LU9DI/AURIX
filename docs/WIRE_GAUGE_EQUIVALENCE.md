# Wire-gauge (AWG) equivalence — opt-in/shadow slice

## Gap

PT-BR electrical text names the same conductor two ways:
imported/legacy `fio 12 awg` and metric `cabo 3,31 mm2`
(or diameter `fio 2,05 mm`). The forms share no size
token, so the AND set empties against a document written
the other way and the relaxed fallback cannot identify
the target among context-word repeaters.

## Slice

Closed exact nominal table, AWG 4..23 (20 gauges), each
with nominal cross-section (mm2, 3 significant figures,
PT-BR decimal comma) and nominal diameter (mm, 2 decimal
places) from the standard AWG definition
(d = 0.127 * 92^((36-n)/39) mm). Forms generated per
gauge: `{n} awg`, `awg {n}`, `{area} mm2`,
`{area} milimetros quadrados`, `{diameter} mm`.
Dot-decimal area/diameter (`3.31 mm2`) is parse-only,
never generated. Nothing is wired into
`ContentIndex.search`; the wrapper
`search_wire_gauge_equivalence` is opt-in/shadow, the
working AND query is untouched, and rescue is additive,
annotated (`wire_gauge_equivalence` +
`transformed_query`), capped at floor(limit*3/10), and
fires only when the AND set is empty. Default behaviour
is byte-identical (zero tracked files modified).

## Guards (refuse, never snap/repair)

- Context token mandatory (`fio`/`fios`/`cabo`/`cabos`/
  `bitola`/`condutor`/`condutores`): bare `12 awg` and
  bare `3,31 mm2` are untouched.
- Other-gauge context refused: `agulha`, `espingarda`,
  `calibre`, `chapa`, `piercing`, `unha`, `cateter`
  (needle/shotgun/sheet-metal gauges are different
  tables).
- Exactly one gauge unit per query; two units (even
  agreeing, `fio 12 awg 3,31 mm2`) refused.
- Off-table values refused, never snapped to nearest:
  commercial metric sizes (`fio 2,5 mm2`, `fio 4 mm2`),
  AWG outside 4..23 (`fio 24 awg`, `fio 2 awg`),
  trailing-zero area (`fio 3,310 mm2`).
- Bare numbers refused: `fio 12`, `fio 3,31`,
  `bitola 12` (ambiguous: AWG vs mm2).
- Leftover digit-bearing terms refused
  (`fio 12 awg 220v`).

## Honest limitations

- Nominal table only: a commercial `4 mm2` cable is NOT
  claimed equal to AWG 11 (4,17 mm2); nearest-size
  substitution is a purchasing decision, not an
  equivalence, and is refused by design.
- Superscript `mm²` and `mm^2` spellings are not parsed;
  stranded vs solid conductor not distinguished.
- Diameter form can in principle match a document that
  mentions `fio` plus an unrelated `2,05 mm` length;
  rescue is empty-AND-only, capped and annotated.
- Synthetic fixture only: mechanism, not real-corpus
  quality. Promotion requires a real consenting corpus
  and Lucas's decision (his gate). Spent holdouts
  (NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Pre-registered synthetic gate (frozen before execution)

NEW deterministic synthetic fixture, per-arm index
(300 fillers + 30 context-word repeaters + 20 targets,
AWG 4..23), tiny standalone AND/relaxed index standing
in for `ContentIndex` in staging (same
`search`/`vocabulary_report` surface; re-check against
the live API on publication). Arms (n=20 each):

- `awg_query`: `fio {n} awg` -> doc `fio {area} mm2`
- `area_query`: `cabo {area} mm2` -> doc `cabo {n} awg`
- `diameter_query`: `fio {diameter} mm` ->
  doc `fio {area} milimetros quadrados`
- `correct`: query already matches its document
- `nonsense`: gauge query, no target in index
- `guard`: 16 guard queries, no target in index

PASS iff every rescue arm has Recall@10 delta >= +0.50,
one-sided sign p < 0.01 and only-baseline = 0;
correct/nonsense/guard result id lists are identical to
baseline for every case; and rescue p95 latency < 80 ms.
No threshold, fixture or arm may change after first
execution; a failure is reported as a failure.
