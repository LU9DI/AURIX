# Weekday equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR schedule texts name a weekday three ways:
full (`horario segunda feira`, `aula terca feira`),
bare (`horario segunda`, `aula terca`) and abbreviated
(`horario seg`, `aula ter`, `plantao sab`). Full and
abbreviated forms share no token, so the AND set empties
against a text written the other way. Date equivalence
(calendar dates) and ordinal PT (`segunda` = 2nd) do
not cover weekday names; the mandatory schedule context
below is what separates this slice from the ordinal
sense.

Declared closed table (never extended or snapped):
`segunda feira`/`segunda`/`seg`,
`terca feira`/`terca`/`ter`,
`quarta feira`/`quarta`/`qua`,
`quinta feira`/`quinta`/`qui`,
`sexta feira`/`sexta`/`sex`, `sabado`/`sab`,
`domingo`/`dom`. Accents folded (`terça` = `terca`,
`sábado` = `sabado`).

Guards (context mandatory, anti-ambiguity):
- A schedule context token is mandatory in the query:
  `horario`, `aula`, `expediente`, `atendimento`,
  `funcionamento`, `reuniao`, `escala`, `plantao`.
  Bare `segunda` / `seg` untouched (ordinal and other
  senses).
- Refused outright: ordinal/other senses (`vez`, `via`,
  `opcao`, `parte`, `temporada`, `edicao`, `chance`,
  `pessoa`, `mao`, `ordem`), relative days (`hoje`,
  `ontem`, `amanha`, `feriado`, `semana` — ranges and
  `fim de semana` are not this equivalence), `sexo` /
  `sexual` (`sex` collision), `dominio` (`dom`
  collision), and an unconsumed `feira` token outside
  the matched span (market sense).
- Exactly one weekday per query (`segunda a sexta`
  range refused); any leftover digit term outside the
  matched span refuses the query (date/time are not
  this equivalence).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated `weekday_equivalence` +
  `transformed_query`, only when AND is empty.
  Default byte-identical.

Honest limitations: plural forms (`segundas`,
`tercas`) and English abbreviations (`mon`, `tue`) not
covered; `segunda`/`terca`/... keep their ordinal
sense outside schedule context, bounded here by the
mandatory context + guards + annotation + slot cap,
still a real risk on real corpora.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): full_query (full form + context against
abbreviated texts, n=7), abbrev_query (abbreviated +
context against full texts, n=7), bare_query (bare +
context against abbreviated texts, n=7), correct,
nonsense, guard. PASS iff: each rescue arm Recall@10
delta >= +0.50, sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
