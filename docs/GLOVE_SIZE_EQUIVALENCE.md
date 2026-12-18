# Glove size equivalence (opt-in/shadow, night63)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
are never reused; this gate is synthetic only.

## Equivalence (PT-BR)

Brazilian work gloves (vaqueta, raspa, couro) are sold
both by number and by letter size for the same nominal
size: `luva tamanho 9` and `luva tamanho G` denote the
same size. This slice maps one spelling to the other,
in both directions, and nothing else:

- `luva tamanho 9` / `luva 9` -> `luva g`
- `luva tamanho g` / `luva g` -> `luva 9`

## Closed declared table (no arithmetic, no snap)

Only these 6 pairs exist for this slice:
6=pp, 7=p, 8=m, 9=g, 10=gg, 11=xg.
Any other number (e.g. 5, 12) or letter form (e.g.
egg, xxg, eg) is refused, never snapped to the nearest
size. No conversion to hand circumference/length in cm
or inches: those are measurements, not this equivalence,
so queries naming them are refused, not converted.

## Mandatory context and refusals

A context token outside the size span is mandatory
(closed list): luva, luvas. Bare `9`, `g` or
`tamanho g` without context is refused.

Refused (transform returns None, baseline untouched):
off-table numbers/letters; two size forms/numbers in
one query; leftover digits/units (e.g. `luva 9 25mm`);
decimals; spelled-out sizes (`luva tamanho nove`);
guard senses: pvc/cano/tubo/conexao/joelho/hidraulico/
rosca/soldavel (pipe-fitting "luva", a different
product), boxe/mma/muay/goleiro/futebol/oz/oncas
(sport gloves sized otherwise), cirurgica/procedimento/
latex/nitrilica/vinil/descartavel (disposable gloves
sold by letter only, no number equivalence),
forno/cozinha (oven mitts), cm/mm/metro(s)/polegadas/
gramas (measurements). Accents and case are folded.

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `glove_size_equivalence`
and `transformed_query`. Non-empty AND results are
returned exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only
letter-form documents, one only number-form documents,
one document per table pair plus distractors; queries
in the opposite spelling (3 phrasings per pair per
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

6 declared pairs only; sizes outside the table
under-fire by design, and manufacturer letter/number
correspondences can vary, which is why this stays
opt-in/shadow. `luva 9` is read as size only with the
closed context list; a quantity sense ("9 luvas")
would also transform — shadow conservatism accepts
this only because rescue fires solely on empty AND
and is annotated/capped. Disposable/sport/pipe-fitting
senses are refused, not converted. Synthetic fixture
proves mechanism, not retrieval quality on real data.
