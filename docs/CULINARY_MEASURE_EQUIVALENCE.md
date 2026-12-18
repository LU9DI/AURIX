# Culinary-measure equivalence — opt-in/shadow slice

## Gap

PT-BR recipe text names the same volume two ways with no
shared token: the household measure (`colher de sopa de
acucar`, `meia xicara de farinha`, `tres colheres de cha
de fermento`) and millilitres (`15 ml de acucar`,
`120 ml de farinha`, `15 ml de fermento`). The AND set
empties against a document written the other way and the
relaxed fallback cannot identify the target among
ingredient repeaters. No queued slice covers household
measures: generic unit conversion converts single
quantities (ml <-> l, g <-> kg) and does not know
`colher`/`xicara`; collective quantities (night27) count
goods, not volumes. Dedupe: grep for
`colher|xicara|culinar` over all
`aurix-night*/MANIFEST*.md` found zero slice hits (the
only code hit in old clones is a morphology fixture word
`colher` in `pt_morphology.py`, not an equivalence).

## Slice

Closed exact table of declared conventional BR culinary
volumes (value in ml -> generated forms; the `ml` form is
always generated, word forms as listed):

| ml  | word form(s)                                       |
|-----|----------------------------------------------------|
| 5   | colher de cha, uma colher de cha                   |
| 10  | colher de sobremesa, uma colher de sobremesa,      |
|     | duas colheres de cha                               |
| 15  | colher de sopa, uma colher de sopa,                |
|     | tres colheres de cha                               |
| 30  | duas colheres de sopa                              |
| 45  | tres colheres de sopa                              |
| 60  | quatro colheres de sopa                            |
| 120 | meia xicara                                        |
| 240 | xicara, uma xicara                                 |
| 480 | duas xicaras                                       |

Parse-only, never generated: numeric multiplier landing
on a table value (`1 colher de sopa`, `2 colheres de
cha`, `2 xicaras`), the spelled unit (`15 mililitros`)
and the attached form (`15ml`). A measure is parsed only
when immediately followed by an optional `de` plus a
content noun (the ingredient); the `de` is dropped for
the `ml` form and inserted for word forms when the
original was numeric or already had `de`. The numeric
`ml` form additionally requires the following noun to be
a known food/ingredient or a culinary context token
(`receita`, `ingredientes`, `preparo`, `culinaria`) in
the query, because bare millilitres are usually not a
spoon measure (`15 ml de perfume` untouched). Nothing
is wired into `ContentIndex.search`; the wrapper
`search_culinary_measure_equivalence` is opt-in/shadow,
the working AND query is untouched, and rescue is
additive, annotated (`culinary_measure_equivalence` +
`transformed_query`), capped at floor(limit*3/10), and
fires only when the AND set is empty. Default behaviour
is byte-identical (zero tracked files modified).

## Guards (refuse, never snap/repair)

- No following content noun (`colher de sopa`, bare
  `15 ml`) — untouched; exactly one measure expression
  per query (`colher de sopa de acucar e xicara de
  farinha` refused, even when both are valid).
- Off-table values never snapped (`20 ml de acucar`,
  `100 ml de leite`, `tres xicaras de farinha` = 720,
  `cinco colheres de sopa` = 75, `colher de cafe` =
  2,5 ml not in table, `meia colher de sopa`).
- Drink/serving nouns refused as the following noun
  (`xicara de cha`, `xicara de cafe`, `xicara de sopa`
  are servings, not measures of an ingredient).
- Medicine/non-food context refused anywhere
  (`remedio`, `xarope`, `dose`, `medicamento`,
  `perfume`, `shampoo`, `detergente`, `tinta`, cutlery
  `talher`/`garfo`/`faca`): a spoon dose is not a recipe
  volume equivalence.
- Decimals/fractions/ranges refused (`7,5 ml`,
  `1/2 xicara`, `1,5 xicara`); any leftover digit term
  outside the matched measure refused
  (`colher de sopa de acucar 2026`).
- Stopword as the following noun refused
  (`colher de sopa de que`, `15 ml de que`).

## Honest limitations

- The table is a declared convention (xicara = 240 ml,
  colher de sopa = 15 ml, colher de cha = 5 ml, colher
  de sobremesa = 10 ml), not a metrological claim:
  household spoons/cups vary and some references use a
  200 ml xicara. Equivalence is at the declared table
  only; promotion needs a real consenting corpus and
  Lucas's decision on the convention.
- Weight measures (`xicara de farinha` in grams),
  `colher de cafe` (2,5 ml), `copo americano` (190 ml),
  heaped/level qualifiers (`colher cheia`, `rasa`) and
  spelled cardinals beyond the table are out of scope.
- The numeric `ml` form with an ingredient outside the
  food whitelist and no culinary context token is
  refused by design, so that direction can miss.
- Synthetic fixture only (mechanism, not real-corpus
  quality). Staging evaluation uses a tiny standalone
  AND/relaxed index with the same
  `search`/`vocabulary_report` surface (no clone in
  staging); re-check against the live `ContentIndex` API
  on publication. pytest is absent in this VM
  (`python3 -m pytest` -> No module named pytest; nothing
  installed), so tests run via the manual harness in the
  test file.

## Pre-registered synthetic gate (frozen before measuring)

NEW synthetic data, deterministic; spent holdouts
(NFCorpus/FiQA/ArguAna/SQuAD) untouched. Arms (n=9 each,
one per table value, distinct ingredient noun per case;
noun repeaters boosted so partial match cannot identify
the target):

- `word_query`: query word form, document `ml` form.
- `numeric_query`: query `ml` form, document word form
  with `de`.
- `correct`: query and document both word form.
- `nonsense`: word query, no target document.
- `guard`: 16 guard queries, no target.

PASS iff: `word_query` and `numeric_query` Recall@10
delta >= +0.50 each, sign p < 0.01 each, only-baseline
== 0 each; `correct`/`nonsense`/`guard` result lists
identical to baseline for every case; rescue p95 < 80 ms.
Anything else is FAIL and is reported as measured.
