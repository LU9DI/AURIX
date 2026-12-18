# Coordinate equivalence (opt-in/shadow) — night21 local slice

Status: LOCAL ONLY, not published, not wired into
`ContentIndex.search`. Default byte-identical: nothing here
runs unless a caller explicitly invokes
`search_coordinate_equivalence`. Promotion to default and
any real-corpus claim are Lucas gates (real consenting
corpus + his decision). Spent holdouts
(NFCorpus/FiQA/ArguAna/SQuAD) are not reused.

## Gap

`coordenadas 23°33'02"S 46°38'00"O` and
`coordenadas -23.5506 -46.6333` name (to the nearest
arcsecond) the same point with almost no shared token, so
an AND query empties against a document written the other
way. No prior local slice (nights 1–20) or merged opt-in
covers geographic coordinates: numeric equivalence does not
parse degrees/minutes/seconds or hemispheres, identifier
join/split does not convert units, and the temperature /
screen-resolution tables do not know lat/long ranges.

## Design

Wrapper only (`aurix/coordinate_equivalence.py`), mirroring
the established opt-in pattern: baseline search untouched;
rescue is additive, capped at `floor(limit*3/10)` when a
relaxed baseline exists (full `limit` only when baseline is
empty), annotated `coordinate_equivalence=True` +
`transformed_query`, and fires **only when the AND set is
empty**. One coordinate pair per query, latitude first.

Canonical form: signed total arcseconds per axis (nearest
arcsecond, ≈31 m of latitude — a declared quantization,
not an exact point identity). Rewrite forms (token
sequences, original excluded, at most 7): DMS with
hemisphere words, DMS with hemisphere letters (O/L and
W/E variants), decimal degrees at 4 and 6 places, each
bare and with hemisphere words.

## Anti-ambiguity guards (refuse, never guess)

- Explicit context token mandatory (`coordenada(s)`,
  `latitude`, `longitude`, `lat`, `long`, `gps`, `mapa`,
  `localizacao`, `geografica`, `geo`): a bare number pair
  is a price/dimension pair, never touched.
- Pair only: a single coordinate, two pairs, or a mixed
  DMS+decimal pair is refused. Latitude first; swapped
  hemispheres refused.
- DMS: `°`/`graus` marker mandatory (plain number triples
  refused), integer minutes/seconds in 0..59 (decimal
  seconds refused), hemisphere mandatory per axis
  (N/S then O/L/W/E or norte/sul/oeste/leste),
  |lat| ≤ 90°, |lon| ≤ 180°, pole/antimeridian only with
  zero minutes and seconds.
- Decimal: 4–6 decimal places per axis (fewer is too
  coarse to equate, more is not equated), explicit sign or
  hemisphere per axis (bare positive pair refused), sign
  and hemisphere must agree, integer part without leading
  zero (except `0` itself), ranges as above, `(0, 0)`
  refused as placeholder.
- Rounding-boundary guard: a decimal whose fractional
  arcsecond lies within 0.05″ of the half-second boundary
  is refused (nearest-arcsecond cell unstable).
- Any leftover digit token outside the pair refuses the
  query; at most 20 unique terms; limit 1..100; ranking
  `current|idf|bm25`; candidates `and|relaxed`.

## Honest limitations

- Equivalence is to the nearest arcsecond cell, not exact:
  two points up to ~31 m apart can share a cell, and a
  document DMS differing by 1″ from the query cell gets no
  rescue.
- Token forms cannot carry a minus sign, so the bare
  decimal rewrite can in principle match a document in the
  opposite hemisphere with identical magnitudes; it only
  fires when AND is empty and is annotated. Hemisphere-word
  forms are tried first.
- Decimal-minutes (`23°33.03'S`), UTM, plus codes and
  geohashes are out of scope and refused/untouched.
- Synthetic fixture only: mechanism evidence, not
  real-corpus quality. The staging evaluation uses a tiny
  standalone AND index (pytest and the repo clone are not
  used in this staging); on publication the wrapper must be
  re-checked against the live `ContentIndex` API
  (`search`/`vocabulary_report`, as in prior slices).

## Pre-registered synthetic gate (frozen before execution)

Written before the first run of the evaluation; the
manifest records this file's sha256.

- Fixture: deterministic synthetic documents (fillers +
  context repeaters sharing only the context word, so
  partial match cannot identify targets) plus one target
  per arm case. Arms, n each:
  - `dms_query` (n=20): DMS-word query, decimal document.
  - `decimal_query` (n=20): signed-decimal query, DMS
    letter document.
  - `correct` (n=20): query form = document form (control).
  - `nonsense` (n=10): valid coordinates, no target
    (control).
  - `guard` (n=16): refused/ambiguous queries (control).
- Pass criteria, all required:
  - `dms_query` and `decimal_query`: Recall@10 delta
    (rescue − baseline) ≥ +0.50 each, one-sided sign-test
    p < 0.01 each, only-baseline hits = 0.
  - `correct`/`nonsense`/`guard`: results identical to
    baseline (ids and order) in every case.
  - Rescue-path p95 latency < 80 ms.
- No real corpus, no holdout, no promotion claim.
