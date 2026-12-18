# Temperature equivalence (°C/°F/K) — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD)
untouched. No personal identifier involved.

## Gap

The same temperature circulates as `25 °C`, `25 graus
celsius`, `77 °F`, `77 graus fahrenheit`, `298,15 K`,
`298,15 kelvin` (PT-BR decimal comma), and signed forms
(`-13 °F`, `menos 13 graus fahrenheit`). Value and scale
tokens both differ across scales, so the AND set empties
and the relaxed fallback ranks by context alone. The
queued unit-conversion slice covers length/mass/volume/
time and explicitly excludes Fahrenheit ("approximate
conversions (miles, Fahrenheit, GB) are deliberately
absent"); numeric equivalence rewrites the same value in
the same (absent) unit and never rescales. Verified
2026-12-18 by grep over the clean `8dc1ad9` repo and
`aurix-night*/MANIFEST*.md`: no celsius/fahrenheit/kelvin
module anywhere in the queue (only the word `temperatura`
as a ranking-fixture topic). Temperature conversion is
exact affine arithmetic, not approximate, so it fits the
exact-only rule of the quantity slices.

## Mechanism

`aurix/temperature_equivalence.py`, opt-in wrapper
`search_temperature_equivalence`. A unit is a signed value
(integer or 1-2 decimal digits, comma or point) plus an
explicit scale: `°C`/`°F`, `celsius`/`fahrenheit`/`kelvin`,
`graus celsius`/`graus fahrenheit`, attached `77f`/`25c`,
or decimal-valued bare `298,15 k`. Sign is `-`/`menos`
(never `+` alone on a word form). Canonical value is exact
Celsius as a `Fraction` (F = C*9/5 + 32, K = C + 273.15).
Equivalent index-token forms for each scale whose value is
exact with at most 2 decimal digits (never rounded):
`<v> c`, `<v> celsius`, `<v> graus celsius`, likewise
`f`/`fahrenheit`, and `<v> k`, `<v> kelvin` (no `graus
kelvin` — incorrect usage). Negative values generate only
sign-preserving forms: `menos <v> graus fahrenheit` etc.
and the (positive) kelvin form; a bare `<v> f` form is
never generated for a negative temperature, because index
tokens drop `-` and it would match the positive value.
Rescue is additive only when the working AND query is
empty, capped at floor(limit*3/10) fresh hits interleaved
after baseline, each annotated
`temperature_equivalence=True` + `transformed_query`. At
most 2 units and 48 rewrites. Stated limitations: a
document writing a negative temperature only as `-13 °F`
(symbol sign, no `menos`) is not rescued, because its
tokens are indistinguishable from `13 °F`; attached
document forms (`77f`) are not generated (query side
accepts them); conversions needing more than 2 decimal
digits (e.g. `100 °F` = 37.777... °C) generate no form in
that scale rather than a rounded one.

## Guards (refuse whole query, baseline untouched)

- Bare `graus` without a scale (angle/alcohol/temperature
  ambiguity), `graus kelvin`, bare integer `298 k`
  (`k` = mil ambiguity; decimal `298,15 k` accepted), and
  a scale word without a valid value refuse.
- Below absolute zero (C < -273.15, F < -459.67, K < 0),
  above 10000 °C equivalent, leading-zero values
  (`025 °C`, a code), 3+ decimal digits or thousands
  separators (`1.000 °C` ambiguous in PT-BR), and
  `-0` refuse; nothing is "corrected" or rounded.
- Context words `angulo`/`inclinacao`/`latitude`/
  `longitude`/`alcool`/`teor`/`rotacao` refuse (other
  `graus` territory).
- A temperature-shaped leftover after parsing (another
  `°`, scale word, or `graus` not consumed by a valid
  unit) refuses.

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/temperature_equivalence.py`,
new deterministic synthetic data. Shared context per arm
(`forno`/`estufa`/`laboratorio`) with repeater documents
matching context and scale words, so partial match cannot
identify targets. Arms, 20 cases each:
`fahrenheit_query` (query `<F> °F forno`, doc `<C> °C
forno`, C = 20..115 step 5), `celsius_query` (query
`<C> graus celsius estufa`, doc `<F> °F estufa`,
C = 120..215 step 5), `kelvin_query` (query `<K> kelvin
laboratorio` with decimal comma, doc `<C> °C laboratorio`,
C = 0..95 step 5); controls `correct` / `nonsense` /
`guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_temperature_equivalence.py`
