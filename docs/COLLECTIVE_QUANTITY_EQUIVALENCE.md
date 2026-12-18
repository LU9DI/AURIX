# Collective-quantity equivalence — opt-in/shadow slice

## Gap

PT-BR retail/recipe text names the same countable quantity
two ways with no shared token: the collective word
(`duzia de ovos`, `duas dezenas de rosas`,
`meia centena de laranjas`) and the bare numeral
(`12 ovos`, `20 rosas`, `50 laranjas`). The AND set empties
against a document written the other way and the relaxed
fallback cannot identify the target among noun repeaters.
No queued slice covers collective quantities: compound
numbers (night-compound) own spelled-out cardinals such as
`vinte e quatro`, fractions own `1/2`-style forms, and
generic unit conversion does not know `duzia`/`dezena`/
`centena`. Dedupe: grep for
`duzia|dezena|centena|dozen` over all
`aurix-night*/MANIFEST*.md` found zero slice hits (the only
code hit in old clones is the comment `dezenas de
segundos` in `offline_brain.py`, not an equivalence).

## Slice

Closed exact table (value -> generated forms; the numeral
is always generated, word forms as listed):

| value | word form(s)                          |
|-------|---------------------------------------|
| 6     | meia duzia                            |
| 10    | dezena, uma dezena                    |
| 12    | duzia, uma duzia                      |
| 20    | duas dezenas                          |
| 24    | duas duzias                           |
| 30    | tres dezenas                          |
| 36    | tres duzias                           |
| 40    | quatro dezenas                        |
| 48    | quatro duzias                         |
| 50    | meia centena, cinco dezenas           |
| 60    | cinco duzias, seis dezenas            |
| 100   | centena, uma centena                  |
| 200   | duas centenas                         |
| 300   | tres centenas                         |

Parse-only, never generated: numeric multiplier
(`2 duzias`, `1 duzia`, `3 centenas`) and the singular
with explicit `uma` where not listed above. A quantity is
parsed only when immediately followed by an optional `de`
plus a content noun token; the `de` is dropped for the
numeral form and inserted for word forms only when the
original was numeric (a no-`de` word original keeps no-`de`
word rewrites). Nothing is wired into
`ContentIndex.search`; the wrapper
`search_collective_quantity_equivalence` is
opt-in/shadow, the working AND query is untouched, and
rescue is additive, annotated
(`collective_quantity_equivalence` + `transformed_query`),
capped at floor(limit*3/10), and fires only when the AND
set is empty. Default behaviour is byte-identical (zero
tracked files modified).

## Guards (refuse, never snap/repair)

- No following content noun (`quanto custa a duzia`,
  bare `12`) — untouched; exactly one quantity expression
  per query (`duzia de ovos e dezena de rosas` refused,
  even when both are valid).
- Guard noun/context refused: time (`12 meses`,
  `100 dias`, `duzia de anos`), money (`100 reais`,
  `50 dolares`), measure (`100 kg`, `50 litros`,
  `12 cm`), percent/degree, and place-value math context
  (`casa das dezenas`, `unidade dezena centena`,
  `ordem`, `posicional`).
- Off-table values never snapped (`13 ovos`, `7 duzias`,
  `quatro centenas` = 400 not in table, `meia dezena`).
- Decimals/fractions/ranges refused (`1,5 duzia`,
  `1/2 duzia`, `12-24 ovos`); any leftover digit term
  outside the matched quantity refused
  (`duzia de ovos 2026`, `12 ovos caixa 3`).
- Stopword as the following noun refused
  (`duzia de que`, `12 de ovos`).

## Honest limitations

- The table is a closed declared set, not full PT-BR
  arithmetic: `quatro centenas`, `dez duzias`,
  `milhar` (ambiguous with place value) and spelled
  cardinals are out of scope; extending needs a
  real-corpus policy decision.
- A numeral+noun query (`12 ovos`) can in principle mean
  a model/size code rather than a count; rescue is
  empty-AND-only, capped and annotated, so the risk is
  bounded but real. Promotion needs a real consenting
  corpus and Lucas's decision.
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
(NFCorpus/FiQA/ArguAna/SQuAD) untouched. Arms (n=14 each,
one per table value, distinct noun per case; noun
repeaters boosted so partial match cannot identify the
target):

- `word_query`: query word form, document numeral form.
- `numeric_query`: query numeral form, document word
  form with `de`.
- `correct`: query and document both word form.
- `nonsense`: word query, no target document.
- `guard`: 16 guard queries, no target.

PASS iff: `word_query` and `numeric_query` Recall@10
delta >= +0.50 each, sign p < 0.01 each, only-baseline
== 0 each; `correct`/`nonsense`/`guard` result lists
identical to baseline for every case; rescue p95 < 80 ms.
Anything else is FAIL and is reported as measured.
