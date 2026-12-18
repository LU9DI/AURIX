# Steak doneness equivalence (opt-in/shadow, night66)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
are never reused; this gate is synthetic only.

## Equivalence (PT-BR <-> EN)

Beef doneness is named in Portuguese in Brazilian menus
and in English in imported recipes/steakhouses. This
slice maps one naming to the other, both directions:

- `carne mal passado` <-> `carne rare`
- `bife ao ponto para mal passado` <-> `bife medium rare`
- `picanha ao ponto` <-> `picanha medium`
- `carne ao ponto para bem passado` <-> `carne medium well`
- `bife bem passado` <-> `bife well done`

## Closed declared table (no snap)

Only these 5 pairs exist. PT variants accepted, all
mapping to the same EN name: `mal passado`/`mal passada`,
`ao ponto para mal`/`ao ponto para mal passado` (and
`passada` forms), `ao ponto`, `ao ponto para bem`/
`ao ponto para bem passado` (and `passada` forms),
`bem passado`/`bem passada`. EN: `rare`, `medium rare`,
`medium`, `medium well`, `well done` (`well-done` folds
to the same tokens). Output is the canonical form
(`mal passado`, `ao ponto para mal passado`, `ao ponto`,
`ao ponto para bem passado`, `bem passado` / EN as above).
Longest phrase wins (`ao ponto` inside a longer phrase,
`medium` inside `medium rare`, `mal passado` inside
`ao ponto para mal passado` are not second spans).
Off-table grades are refused, never snapped: `selada`/
`bleu`/`azul` (very rare), `ao ponto menos`/`ao ponto
mais`, `quase bem passado`, temperatures in degrees.

## Mandatory context and refusals

A beef context token outside the doneness span is
mandatory (closed list): carne, bife, picanha, file,
contrafile, alcatra, maminha, churrasco, steak, beef.
Bare `mal passado` / `rare` is refused. Exactly one
doneness span is required: two spans, a PT and an EN
span together, or stray doneness vocabulary outside the
span (`ponto`, `passado`, `rare`, `medium`, `well`,
`done`, `mal`, `bem`) refuse. Any digit refuses
(temperature/weight not modelled).

Guard senses refused: frango/galinha/peixe/salmao/atum/
camarao/porco/suino/cordeiro/ovo/omelete (other proteins
whose doneness scale differs or is unsafe to equate),
hamburguer, selado/selada/bleu/azul, onibus/costura/
cruz/vista/venda/taxi/encontro/arquivo (other `ponto`/
`file` senses). Accents and case are folded.

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `steak_doneness_equivalence`
and `transformed_query`. Non-empty AND results are
returned exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only
PT-form documents, one only EN-form documents, one
document per table pair plus distractors; queries in
the opposite naming (3 phrasings per pair per direction,
n=15 per direction). A tiny standalone AND index stands
in for the real index (no clone; pytest absent in this
VM, declared, nothing installed; tests run via a manual
harness). This measures mechanism, not a real corpus.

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

5 declared grades only; regional variants (`ao ponto
menos/mais`, `selada`, `bleu`) under-fire by design.
Doneness names are a menu convention: actual internal
temperature for each name varies by house/country, which
is why this stays opt-in/shadow. Other proteins are
guarded out, not modelled. Synthetic fixture proves
mechanism, not retrieval quality on real data.
