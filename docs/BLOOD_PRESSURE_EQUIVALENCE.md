# PT-BR blood-pressure equivalence (opt-in / shadow)

Status: local slice, NOT published, NOT wired into
`ContentIndex.search`. Default behaviour byte-identical.
Promotion to default is Lucas's gate (real consenting
corpus + his decision); spent holdouts
(NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Gap

Brazilian colloquial blood pressure drops the trailing
zero: `pressao 12 por 8`, `doze por oito`, `12x8` mean
exactly `120/80 mmHg`. Both value tokens differ from the
clinical presentation, so an AND query empties against a
document written the other way, and relaxed partial match
cannot identify the target among repeaters sharing the
context words. No queued/merged slice covers this:
numeric equivalence never rescales, fraction/percent/
clock-time/calendar-period slices do not parse a
systolic/diastolic pair, and no `pressao`/`mmhg` module
exists in the repo or the local night queue.

## Mechanism (wrapper only, zero tracked files modified)

`aurix/blood_pressure_equivalence.py` parses one reading
per query, only with an explicit context token
(`pressao`, `arterial`, `mmhg`, `hipertensao`,
`sistolica`, `diastolica` -- accent-folded). Presentations:
full `120/80`, `120x80`, `120 por 80`; colloquial
`12 por 8`, `12x8`, `12/8`; word colloquial
`doze por oito` (values 4..26, incl. `vinte e um`).
Canonical form is exact integer mmHg `(systolic,
diastolic)`. Generated token forms: `120 80`,
`120 por 80`, `120 80 mmhg`, and -- only when both values
are exact multiples of 10 -- `12 por 8` and
`doze por oito`. Nothing is rounded. Rescue is additive
only when the working AND query is empty, capped at
`floor(limit*3/10)` fresh hits interleaved after baseline
hits, each annotated `blood_pressure_equivalence=True`
plus `transformed_query`; baseline hits annotated False.

## Guards (anti-ambiguity)

- No context token -> refuse (`12 por 8` alone is a
  multiplication, a score, a ratio: untouched).
- Scale disambiguation is strict: both values <= 30/20
  means colloquial x10; systolic >= 50 and diastolic
  >= 25 means full mmHg; anything between or mixed
  (`120 por 8`, `35 por 20`) is refused, never guessed.
- Physiological range only: systolic 50..260, diastolic
  25..160, systolic > diastolic (inverted refused).
- Refuse zero, leading-zero codes, negatives, decimals
  (`12,5 por 8`, `doze e meio` not parsed), ranges,
  chained readings (`12 por 8 por 6`, `120/80/60`), more
  than one reading per query, and any leftover
  number-separator-number pattern after collapsing.
- Word forms parse/generate only for the colloquial
  scale; full-scale words (`cento e vinte`) not parsed.

## Limitations (declared)

- Half readings (`12 e meio por 8`, `12,5 por 8`) and
  non-multiple-of-10 values (e.g. `121/79`) get no
  colloquial form -- exactness over coverage.
- A document written only as `12/8` without any context
  word is still rescued from a context query (context
  terms stay in the transformed query, so such a document
  must share them; otherwise no rescue -- by design).
- Synthetic fixture only: mechanism evidence, not
  real-corpus quality.

## Pre-registered synthetic gate (frozen before execution)

Fixture `aurix/evaluation/blood_pressure_equivalence.py`:
300 fillers; repeaters per context (`exame`, `consulta`,
`retorno`) sharing context words, `por`, `mmhg` and every
digit token, so partial match cannot identify targets;
20 targets per arm. Arms: `colloquial_query` (doc full
mmHg), `full_query` (doc colloquial), `word_query`
(doc full, query in words). Controls: `correct` (query
already in document form), `nonsense` (valid reading, no
document), `guard` (refused forms above).

PASS iff every arm Recall@10 delta >= +0.50, one-sided
sign-test p < 0.01, only-baseline == 0; correct /
nonsense / guard results identical to baseline (modulo
annotations, all False); rescue p95 < 80 ms.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_blood_pressure_equivalence.py`
