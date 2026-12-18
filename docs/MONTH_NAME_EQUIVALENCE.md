# Month name/number equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR texts name the same month by full name
(`relatorio janeiro`), abbreviation (`relatorio jan`)
or number (`relatorio mes 1` / `mes 01`). Name and
number share no token, so the AND set empties against
a text written the other way. No queued slice covers
it: dedupe grep 2026-12-18 over all
`aurix-night*/MANIFEST*.md` (nights 3,5,6,8-47
present) for `janeiro|month_name|nome do mes` found
only `rio de janeiro` inside the state-UF manifest
(geography, distinct). Closest neighbours distinct:
weekday equivalence (days, not months), calendar
period (durations, not month identity), clock time,
state UF. Live GitHub main was NOT re-checked this
run; re-dedupe against live main is mandatory before
publication.

Declared closed table (12 rows, never extended or
snapped): 1=janeiro/jan, 2=fevereiro/fev,
3=marco/mar, 4=abril/abr, 5=maio/mai, 6=junho/jun,
7=julho/jul, 8=agosto/ago, 9=setembro/set,
10=outubro/out, 11=novembro/nov, 12=dezembro/dez.
Forms per row: full name, 3-letter abbreviation,
`mes N`, `mes NN` (zero-padded). Bare numbers are
never a form; `mes 13`, `mes 0`, `mes 00`, `mes 001`,
decimals (`mes 1,0`) and spelled numbers (`mes um`)
are refused, never snapped to a neighbour month.

Guards (context mandatory, anti-ambiguity):
- A calendar context token is mandatory OUTSIDE the
  matched span: `agenda`, `calendario`, `competencia`,
  `mes`, `prazo`, `relatorio`, `vencimento`. Bare
  `janeiro`, bare `jan` and bare `mes 1` (no outside
  context) are untouched. `mes janeiro` is accepted
  (`mes` is the outside context).
- Refused outright when present outside the matched
  span: place/person senses (`rio`, `cidade`,
  `estado`, `praia`, `oceano`, `nome`, `sobrenome`,
  `pessoa`, `antonio`) — `rio de janeiro` and
  `marco antonio` never rescue.
- Exactly one month expression per query (two names,
  name+number, or two numbers refuse). Leftover digit
  terms refuse, except exactly one 4-digit year in
  1900..2099, which is preserved verbatim in every
  rewrite (`vencimento janeiro 2024` ->
  `vencimento mes 1 2024`).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `month_name_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: month identity only — a person
named Marco/Abril/Maio with a calendar context token
can still be rescued against a numeric-month query,
and abbreviations `mar`/`set`/`out`/`dez` carry
other senses the context token only partly fences;
hence opt-in/shadow. Synthetic fixture only
(mechanism, not real-corpus quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): name_query (full name + context against
`mes N` texts, n=12), abbrev_query (abbreviation +
context against full-name texts, n=12), numeric_query
(`mes N` + context against full-name texts, n=12),
year_query (full name + context + year against
`mes N` + year texts, n=12), correct, nonsense,
guard. Repeaters share only the context token
(boosted) so partial match cannot identify targets.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
