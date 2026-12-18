# Card suit equivalence (opt-in/shadow, night67)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
are never reused; this gate is synthetic only.

## Equivalence (PT-BR <-> EN)

Playing-card suits are named in Portuguese in Brazilian
card-game material and in English in imported rules,
poker material and deck listings. This slice maps one
naming to the other, both directions:

- `carta copas` <-> `carta hearts`
- `carta ouros` <-> `carta diamonds`
- `carta paus` <-> `carta clubs`
- `carta espadas` <-> `carta spades`

## Closed declared table (no snap)

Only these 4 pairs exist: copas/hearts, ouros/diamonds,
paus/clubs, espadas/spades. Singular variants accepted,
all mapping to the canonical plural of the other side:
PT copa/ouro/pau/espada, EN heart/diamond/club/spade.
Output is always the canonical plural form. Off-table
names are refused, never snapped: `diamante(s)` (gem,
not the PT suit name), `trevo(s)` (clover, literal
translation of clubs), `coracao` (anatomy, literal
translation of hearts), `coringa`/`joker` (not a suit),
tarot suits.

## Mandatory context and refusals

A card context token outside the suit span is mandatory
(closed list, 16 tokens): carta, cartas, baralho,
naipe, naipes, truco, poker, poquer, buraco, canastra,
sueca, bridge, card, cards, deck, suit. Bare `copas` /
`hearts` is refused. Exactly one suit span is required:
two suits, or a PT and an EN suit together, refuse.
Any digit refuses (card rank in digits not modelled;
rank words such as as/rei/dama/valete pass through
untranslated).

Guard senses refused: mundo/futebol/vinho/cristal/
cozinha (copa as cup/tournament), anel/alianca/joia/
mineracao/garimpo (ouro as gold), madeira/lenha/arvore
(pau as stick/wood), samurai/medieval/guerra (espada
as sword), diamante/diamantes/trevo/trevos/coracao/
coracoes/coringa/joker/tarot/taro/espanhol (off-table
or other-deck naming). Accents and case are folded.

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `card_suit_equivalence` and
`transformed_query`. Non-empty AND results are returned
exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only
PT-form documents, one only EN-form documents, one
document per table pair plus distractors; queries in
the opposite naming (3 phrasings per pair per direction,
n=12 per direction). A tiny standalone AND index stands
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

4 declared suits of the French deck only; Spanish-deck
and tarot naming under-fire by design (guarded out).
Singular variants are accepted but output is canonical
plural, so a singular-form corpus is not matched by the
rescue query. Rank words pass through untranslated and
digit ranks refuse. Synthetic fixture proves mechanism,
not retrieval quality on real data.
