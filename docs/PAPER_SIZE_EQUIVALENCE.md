# Paper-size equivalence (opt-in/shadow) — night22 local slice

Status: LOCAL ONLY, not published, not wired into
`ContentIndex.search`. Default byte-identical: nothing here
runs unless a caller explicitly invokes
`search_paper_size_equivalence`. Promotion to default and
any real-corpus claim are Lucas gates (real consenting
corpus + his decision). Spent holdouts
(NFCorpus/FiQA/ArguAna/SQuAD) are not reused.

## Gap

`papel a4` and `papel 210x297 mm` / `folha 21x29,7 cm`
name the same sheet with no shared size token, so an AND
query empties against a document written the other way.
No prior local slice (nights 1-21) or merged opt-in covers
paper formats: screen resolution maps display labels to
pixel pairs, unit conversion converts a single quantity,
and neither knows the ISO 216 / carta / oficio table.

## Design

Wrapper only (`aurix/paper_size_equivalence.py`), mirroring
the established opt-in pattern: baseline search untouched;
rescue is additive, capped at `floor(limit*3/10)` when a
relaxed baseline exists (full `limit` only when baseline is
empty), annotated `paper_size_equivalence=True` +
`transformed_query`, and fires **only when the AND set is
empty**. One paper size per query.

Closed exact table (mm, width x height): ISO 216
A0 841x1189, A1 594x841, A2 420x594, A3 297x420,
A4 210x297, A5 148x210, A6 105x148, A7 74x105,
A8 52x74, A9 37x52, A10 26x37; carta/letter 216x279;
oficio (BR) 216x330. Rewrite forms (original excluded,
at most 9): label(s), `210x297`, swapped `297x210`
(rotated sheet is the same size; orientation is not
distinguished), `210x297 mm`, `210 297 mm`,
`210 por 297 milimetros`, cm forms `21x29,7 cm` and
spaced-token `21 29 7 cm`. Centimetre values are exact
tenths derived from the integer mm table, never rounded.

## Anti-ambiguity guards (refuse, never guess)

- Explicit context token mandatory (`papel`, `papeis`,
  `folha`, `folhas`, `sulfite`, `impressora`, `impressao`,
  `resma`): bare `a4` is a car model, bare `carta` is
  mail, bare `oficio` is an official document.
- Vehicle/mail/other-size context refused even with a
  context token (`audi`, `carro`, `automovel`, `veiculo`,
  `sedan`, `correio`, `legal`).
- Exactly one size unit: two labels, or a label plus
  dimensions, refused even when they agree. Spaced label
  `a 4` refused (article ambiguity); `a11`+ refused.
- Dimensions must match the table exactly (either
  orientation): off-table pairs (`200x300`, `210x298`)
  refused, never snapped to the nearest size.
- Millimetre forms are integers only (decimal mm
  refused); centimetre forms carry at most one decimal
  digit and require the unit (`21x29,7` bare refused);
  bare compact dimensions are read as mm only.
  Spaced dimensions require `mm`/`milimetros`.
- Leading zeros, zero, negatives, chained dimensions
  (`210x297x5`), inch forms (`8,5x11 polegadas`, out of
  scope) and any leftover digit token refused.
- At most 20 unique terms; limit 1..100; ranking
  `current|idf|bm25`; candidates `and|relaxed`.

## Honest limitations

- Orientation is not distinguished: `297x210` (landscape
  A4) equates with `a4`; a query that cares about
  orientation gets annotated shadow rescue only, on an
  empty AND.
- US Legal (216x356), Tabloid, B/C series, envelope
  sizes and inch forms are out of scope and refused.
- Spaced-token cm form (`21 29 7 cm`) can in principle
  match a document containing those tokens separately;
  it only fires when AND is empty and is annotated.
  Compact/label forms are tried first.
- Synthetic fixture only: mechanism evidence, not
  real-corpus quality. The staging evaluation uses a tiny
  standalone AND index (pytest and the repo clone are not
  used in this staging); on publication the wrapper must
  be re-checked against the live `ContentIndex` API
  (`search`/`vocabulary_report`, as in prior slices).

## Pre-registered synthetic gate (frozen before execution)

Written before the first run of the evaluation; the
manifest records this file's sha256.

- Fixture: deterministic synthetic documents (fillers +
  context repeaters sharing only the context word, so
  partial match cannot identify targets). Only 13
  standard sizes exist in the table, so each arm gets its
  own index (reusing sizes across arms in one index would
  cross-contaminate: a same-size document in the other
  form would satisfy AND and correctly suppress rescue).
  Arms, n each:
  - `label_query` (n=13): `papel <label>` query,
    mm-dimension document, one case per table size.
  - `dims_query` (n=13): `folha <w>x<h> mm` query,
    label document (carta case uses `letter` document).
  - `cm_query` (n=13): `papel <w>x<h> cm` query
    (PT-BR decimal comma), label document.
  - `correct` (n=13): query form = document form
    (control).
  - `nonsense` (n=10): valid sizes, no target (control).
  - `guard` (n=16): refused/ambiguous queries (control).
- Pass criteria, all required:
  - `label_query`, `dims_query` and `cm_query`:
    Recall@10 delta (rescue - baseline) >= +0.50 each,
    one-sided sign-test p < 0.01 each, only-baseline
    hits = 0.
  - `correct`/`nonsense`/`guard`: results identical to
    baseline (ids and order) in every case.
  - Rescue-path p95 latency < 80 ms.
- No real corpus, no holdout, no promotion claim.
