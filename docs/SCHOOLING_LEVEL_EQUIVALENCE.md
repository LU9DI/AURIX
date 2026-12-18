# Schooling-level equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR job ads and CVs name the same schooling
level two ways: the pre-1996 terms `primeiro grau` /
`segundo grau` / `terceiro grau` (still common in
requirements and older CVs) and the current LDB terms
`ensino fundamental` / `ensino médio` / `ensino
superior` (also `nível superior`). The level tokens
share nothing (`segundo grau` vs `ensino medio`), so
the AND set empties against a listing written the
other way.

Declared closed table (never extended or snapped):
level 1 = `primeiro grau` / `1o grau` / `1 grau` /
`ensino fundamental`; level 2 = `segundo grau` /
`2o grau` / `2 grau` / `ensino medio`; level 3 =
`terceiro grau` / `3o grau` / `3 grau` / `ensino
superior` / `nivel superior`. (`1º` folds to `1o`.)
Not in the table and never parsed: `ensino tecnico`,
`pos graduacao`, `quarto grau`, bare `fundamental` /
`medio` / `superior` / `grau`.

Guards (context mandatory, anti-ambiguity):
- An education context token is mandatory in the
  query: `completo`, `completa`, `incompleto`,
  `incompleta`, `cursando`, `concluido`, `concluida`,
  `escolaridade`, `formacao`, `diploma`, `curriculo`,
  `requisito`, `requisitos`, `vaga`, `vagas`. Bare
  `segundo grau` / `ensino medio` untouched (a bare
  rewrite to `segundo grau` could rescue burn or
  maths documents).
- Non-education `grau` contexts refused outright:
  `queimadura(s)`, `equacao`, `funcao`, `polinomio`,
  `primo`, `prima`, `parentesco`, `temperatura`,
  `alcool`, `miopia`, `lente`, `oculos`, `dioptria`,
  `tribunal`, `instancia`, `crime`, `homicidio`.
- Exactly one level per query; any leftover level
  word (`fundamental`, `medio`, `superior`, `grau`,
  ordinal grau words) or digit term outside the
  matched span refuses the query.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `schooling_level_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): old_query (`N grau` + context against
`ensino ...` listings, n=8) and new_query (`ensino
...` / `nivel superior` + context against `N grau`
listings, n=8), correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0; correct/nonsense/
guard identical to baseline; rescue p95 < 80 ms.
Synthetic only (mechanism, not real-corpus quality);
no holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion = Lucas gate (real consenting
corpus + his decision).
