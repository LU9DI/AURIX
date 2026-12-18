# Martial-arts belt colour equivalence (opt-in/shadow, night69)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
(NFCorpus, FiQA, ArguAna, SQuAD shadow) are never reused;
this gate is synthetic only.

## Equivalence (PT-BR <-> EN)

Belt grades are named `faixa <cor>` in Brazilian martial
arts material and `<colour> belt` in English material,
with the word order flipped. This slice maps one naming
to the other, both directions:

- `judo faixa branca` <-> `judo white belt`
- `judo faixa cinza` <-> `judo grey belt`
- `judo faixa amarela` <-> `judo yellow belt`
- `judo faixa laranja` <-> `judo orange belt`
- `judo faixa verde` <-> `judo green belt`
- `judo faixa azul` <-> `judo blue belt`
- `judo faixa roxa` <-> `judo purple belt`
- `judo faixa marrom` <-> `judo brown belt`
- `judo faixa vermelha` <-> `judo red belt`
- `judo faixa preta` <-> `judo black belt`

This is a naming equivalence only: it does NOT claim the
same colour means the same grade/rank in every art
(grading order differs between judo, karate, jiu-jitsu
and others), and no rank ordering is modelled.

## Closed declared table (no snap)

Only these 10 colour pairs exist: branca/white,
cinza/grey, amarela/yellow, laranja/orange, verde/green,
azul/blue, roxa/purple, marrom/brown, vermelha/red,
preta/black. Declared variants accepted, all mapping to
the canonical singular of the other side: PT plurals
(`faixas pretas`, `faixas azuis`, `faixas marrons`, ...),
EN plurals (`black belts`, ...) and EN `gray` -> cinza
(output is always `grey`). Off-table colours are refused,
never snapped: `faixa rosa`/`pink belt`, `faixa dourada`/
`gold belt`, `faixa coral`/`coral belt` (a real jiu-jitsu
grade, deliberately not modelled), `faixa prateada`/
`silver belt`. `cinturao <cor>` (championship-belt
wording) is not modelled and refuses.

## Mandatory context and refusals

A martial-arts context token outside the belt span is
mandatory (closed list, 14 tokens): judo, karate,
jiujitsu, taekwondo, kungfu, aikido, hapkido, tatame,
dojo, marciais, martial, graduacao, sensei, kimono.
Bare `faixa preta` / `black belt` is refused. Exactly one
belt span is required: two belts, or a PT and an EN belt
together, refuse. Any digit refuses (dan/kyu grade
numbers such as `1o dan` not modelled).

Guard senses refused: pedestre, etaria, salarial, preco,
gaza, litoral, areia, dominio (`faixa` as crosswalk / age
band / salary band / price band / Gaza Strip / coastal
strip / sand strip / domain band), transito, rodovia,
cinturao, campeao, boxe, mma, ufc (championship-belt and
combat-sport senses not modelled), tinta, cabelo, roupa
(colour senses), rosa, dourada, coral, prateada, pink,
gold, silver (off-table colours). Accents and case are
folded (`graduação` = `graduacao`, `judô` = `judo`).

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `martial_belt_equivalence` and
`transformed_query`. Non-empty AND results are returned
exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only PT-form
documents, one only EN-form documents, one document per
table pair plus distractors; queries in the opposite
naming (3 phrasings per pair per direction, n=30 per
direction). A tiny standalone AND index stands in for the
real index (no clone; pytest absent in this VM, declared,
nothing installed; tests run via a manual harness). This
measures mechanism, not a real corpus.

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

10 declared colours only; coral/gold/silver/pink belts
and dan/kyu numbering under-fire by design (guarded
out). Plural variants are accepted but output is
canonical singular, so a plural-form corpus is not
matched by the rescue query. EN->PT emits the feminine
`faixa <cor>` form only. Same colour does not imply same
rank across arts; no ordering is claimed. Synthetic
fixture proves mechanism, not retrieval quality on real
data.
