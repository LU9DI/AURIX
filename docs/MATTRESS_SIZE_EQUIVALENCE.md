# Mattress-size equivalence — opt-in/shadow slice

## Gap

PT-BR retail text names the same mattress size three ways
with no shared token: the trade name (`colchao casal`),
centimetres (`colchao 138x188`, `colchao 138 x 188 cm`)
and metres with PT-BR decimal comma (`colchao 1,38x1,88 m`,
`colchao 1,38 x 1,88 metros`). The AND set empties against
a document written another way and the relaxed fallback
cannot identify the target among context-word repeaters.
No queued slice covers mattress sizes (screen-resolution
owns `1920x1080`-style dimensions under a screen context;
here a mattress/bed context token is mandatory and screen
context is refused; generic unit conversion does not know
trade names).

## Slice

Closed exact table, declared BR trade convention
(width x length, cm):

| name          | cm      |
|---------------|---------|
| berco         | 70x130  |
| mini cama     | 70x150  |
| solteiro      | 88x188  |
| solteiro king | 96x203  |
| viuva         | 128x188 |
| casal         | 138x188 |
| queen         | 158x198 |
| king          | 193x203 |

Forms generated per size: the name, `{w}x{l}`,
`{w} x {l} cm`, `{w/100}x{l/100} m` and
`{w/100} x {l/100} metros`, metres always 2 decimal
places with PT-BR comma (`0,70x1,30 m`). Parse-only, never
generated: dot-decimal metres (`1.38x1.88 m`) and the
`queen size` / `king size` aliases. Nothing is wired into
`ContentIndex.search`; the wrapper
`search_mattress_size_equivalence` is opt-in/shadow, the
working AND query is untouched, and rescue is additive,
annotated (`mattress_size_equivalence` +
`transformed_query`), capped at floor(limit*3/10), and
fires only when the AND set is empty. Default behaviour
is byte-identical (zero tracked files modified).

## Guards (refuse, never snap/repair)

- Context token mandatory (`colchao`/`colchoes`/`cama`/
  `camas`): bare `casal`, `queen` and `138x188` are
  untouched.
- Other-domain context refused: `casamento`, `noivos`,
  `estado`, `civil` (marital status), `banda`, `musica`,
  `show` (Queen the band), `tela`, `tv`, `monitor`,
  `resolucao` (screen dimensions).
- Exactly one size unit per query; two units (even
  agreeing, `colchao casal 138x188`) refused. Longest
  name wins, so `solteiro king` is one unit, never
  `solteiro` + `king`.
- Off-table dimensions refused, never snapped:
  `colchao 140x190`, `colchao 138x189`,
  `colchao 1,40x1,90 m`.
- Swapped orientation refused, never repaired:
  `colchao 188x138` (width x length is the convention).
- Height-bearing triples refused:
  `colchao 138x188x25` (leftover dimension).
- Bare numbers / wrong unit refused: `colchao 138`,
  `colchao 138x188 mm`, `colchao 54x74 polegadas`.
- Leftover digit-bearing terms refused
  (`colchao casal 2 lugares`).

## Honest limitations

- The table is one declared BR trade convention, not a
  universal truth: some retailers sell e.g. `king` as
  186x198 or `super king` as 193x203; those spellings are
  refused here, not snapped, and extending the table is a
  policy decision with a real corpus, not a guess.
- `berco` (70x130) is the American-crib convention; the
  smaller 60x130 crib has no name form here.
- Name forms can in principle match a document that
  mentions `cama` plus an unrelated `casal`/`queen`;
  rescue is empty-AND-only, capped, annotated.
- Synthetic fixture only: mechanism, not real-corpus
  quality. Promotion requires a real consenting corpus
  and Lucas's decision (his gate). Spent holdouts
  (NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Pre-registered synthetic gate (frozen before execution)

NEW deterministic synthetic fixture, per-arm index
(300 fillers + 30 context-word repeaters + 8 targets, one
per table size), tiny standalone AND/relaxed index
standing in for `ContentIndex` in staging (same
`search`/`vocabulary_report` surface; re-check against
the live API on publication). Arms (n=8 each):

- `name_query`: `colchao {name}` -> doc `colchao {w}x{l}`
- `cm_query`: `colchao {w}x{l}` -> doc
  `colchao {w/100}x{l/100} m`
- `meters_query`: `colchao {w/100}x{l/100} m` -> doc
  `colchao {name}`
- `correct`: query already matches its document
- `nonsense`: name query, no target in index
- `guard`: 16 guard queries, no target in index

PASS iff every rescue arm has Recall@10 delta >= +0.50,
one-sided sign p < 0.01 and only-baseline = 0;
correct/nonsense/guard result id lists are identical to
baseline for every case; and rescue p95 latency < 80 ms.
No threshold, fixture or arm may change after first
execution; a failure is reported as a failure.
