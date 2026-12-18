# Photo print size equivalence (opt-in/shadow, night64)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
are never reused; this gate is synthetic only.

## Equivalence (PT-BR)

Printed-photo sizes are sold in Brazil both by the
nominal centimetre pair and by the inch pair for the
same standard print: `foto 10x15` (cm) and `foto 4x6`
(polegadas) denote the same standard size. This slice
maps one spelling to the other, in both directions,
and nothing else:

- `foto 10x15` / `foto 10 x 15 cm` -> `foto 4x6`
- `foto 4x6` / `foto 4 x 6 polegadas` -> `foto 10x15`

The cm pairs are the rounded nominal trade sizes, not
exact inch conversions (4x6 in = 10.16x15.24 cm); the
table is a declared convention, which is why this
stays opt-in/shadow.

## Closed declared table (no arithmetic, no snap)

Only these 6 pairs exist for this slice (cm <-> pol):
10x15=4x6, 13x18=5x7, 15x21=6x8, 20x25=8x10,
20x30=8x12, 30x45=12x18.
The two sides share no pair, so a bare pair is
unambiguous within the table. Any other pair (e.g.
9x12, 11x15, 3x5, 10x20), a reversed pair (15x10,
6x4; orientation is not modelled), or a decimal pair
is refused, never snapped or converted by arithmetic.
An explicit unit contradicting the pair's side
(`foto 10x15 polegadas`, `foto 4x6 cm`) is refused.

## Mandatory context and refusals

A context token outside the size span is mandatory
(closed list): foto, fotos, fotografia, fotografica,
fotografico, revelacao, impressao, moldura, molduras,
retrato, retratos. Bare `10x15` / `4x6` without
context is refused.

Refused (transform returns None, baseline untouched):
off-table/reversed/decimal pairs; two size pairs in
one query; leftover digits/units (e.g. quantity
`foto 10x15 20 unidades`); spelled-out sizes; guard
senses: tela/monitor/tv/celular/notebook (screens),
a4/a3/carta/oficio (paper sizes, another slice),
colchao/cama, pneu, azulejo/piso/porcelanato/
revestimento (tile), madeira/mdf, vidro/janela,
tapete/cortina. Accents and case are folded.

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `photo_print_size_equivalence`
and `transformed_query`. Non-empty AND results are
returned exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only
inch-form documents, one only cm-form documents, one
document per table pair plus distractors; queries in
the opposite spelling (3 phrasings per pair per
direction, n=18 per direction). A tiny standalone AND
index stands in for the real index (no clone; pytest
absent in this VM, declared, nothing installed; tests
run via a manual harness). This measures mechanism,
not a real corpus.

PASS requires all of:
- Recall@10 with rescue >= 0.95 in each direction, and
  strictly above the AND-only baseline in each direction;
- only-baseline successes = 0 (rescue never loses a hit
  the baseline had, on the gated queries);
- controls identical baseline vs rescue: correct-form
  queries, nonsense queries, guard/refusal queries
  (100% identical result lists);
- rescue p95 latency < 5 ms on the fixture.

## Limitations

6 declared pairs only; other standard sizes (e.g.
9x12, 25x38/10x15 pol, whose inch pair collides with
the 10x15 cm pair) under-fire by design, and labs'
nominal cm rounding can vary. Orientation (portrait
vs landscape) is not modelled: reversed pairs are
refused. `moldura 20x30` is read as print size only
with the closed context list; a frame's outer
dimensions could differ — shadow conservatism accepts
this only because rescue fires solely on empty AND
and is annotated/capped. Synthetic fixture proves
mechanism, not retrieval quality on real data.
