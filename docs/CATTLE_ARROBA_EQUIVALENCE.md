# Cattle arroba equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR cattle trade states carcass weight in
arrobas (`boi 18 arrobas`, `novilho 16 arrobas`),
while technical/frigorifico texts state the same
weight as `boi 270 kg` / `270 quilos`. Value and
system differ, so the AND set empties against a text
written the other way. No queued slice (nights
3,5,6,8-43) covers arroba: dedupe grep 2026-12-18
over all `aurix-night*/MANIFEST*.md` for `arroba`
found nothing; closest neighbours are distinct
(coletivo duzia/dezena is count, culinaria is volume,
AC night43 refused bare tonelada as weight sense but
does no weight conversion). Live GitHub main was NOT
re-checked this run; re-dedupe against live main is
mandatory before publication.

Declared closed table (never extended or snapped):
12 rows, arroba <-> kg with 1 arroba = 15 kg exact
(BR cattle arroba): 6 = 90; 8 = 120; 10 = 150;
12 = 180; 14 = 210; 15 = 225; 16 = 240; 17 = 255;
18 = 270; 19 = 285; 20 = 300; 22 = 330. Every value
is unique per system, so reverse lookup is exact.
Accepted shapes: `18 arrobas`, `18 arroba`,
`18arrobas`, `270 kg`, `270kg`, `270 quilos`,
`270 quilogramas`. The `@` symbol form (`18@`) is
NOT accepted: the tokenizer drops `@`, leaving a bare
number indistinguishable from price/age/model, so it
is refused rather than guessed. Half arrobas
(`16,5 arrobas` = 247,5 kg) are off-table and
refused, never snapped to 16 or 17. Off-table values
(`13 arrobas`, `21 arrobas`, `200 kg`, `272 kg`) are
refused likewise. Tonelada/grama/libra/saca are
refused (other systems/senses).

Guards (context mandatory, anti-ambiguity):
- A cattle context token is mandatory in the query:
  `boi`, `vaca`, `novilho`, `novilha`, `garrote`,
  `bezerro`, `bezerra`, `nelore`, `gado`, `carcaca`,
  `pecuaria`, `frigorifico`, `abate`. Bare
  `18 arrobas` / `270 kg` untouched; no bare/implicit
  number form (`boi 18` could be age/price/head).
- Refused outright when present outside the matched
  span: live-weight sense, which is NOT the same
  quantity as carcass arroba (`vivo`, `viva`,
  `rendimento`), digital sense (`email`,
  `instagram`, `usuario`, `login`), other-goods
  arroba (`cafe`, `algodao`, `acucar`, `saca`,
  `sacas`), other animals (`porco`, `frango`,
  `cavalo`), other systems (`tonelada`, `toneladas`,
  `gramas`, `libras`), `preco`, `reais`, `idade`,
  `meses`, `anos`.
- Exactly one weight per query; any leftover digit
  term or leftover system token (`arroba(s)`/`kg`/
  `quilos`/`quilogramas`) outside the matched span
  refuses the query; leading zeros (`018`), zero and
  spelled numbers refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `cattle_arroba_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: the conversion is a nominal unit
identity (1 @ = 15 kg); a kg text that means live
weight without saying `vivo` can still be rescued
against a carcass-arroba query — the guard removes
the explicit case only, which is why this stays
opt-in/shadow. Regional/historical arroba variants
outside BR cattle are out of scope and guarded by
the mandatory cattle context. Synthetic fixture only
(mechanism, not real-corpus quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index
(staging has no repo clone; same
search/vocabulary_report surface; re-check live
ContentIndex API on publication): arroba_query
(`N arrobas` + context against `M kg` texts, n=12),
kg_query (`M kg` + context against `N arrobas`
texts, n=12), quilos_query (`M quilos` + context
against `N arrobas` texts, n=12), attached_query
(`Mkg` + context against `N arrobas` texts, n=12),
correct, nonsense, guard. Repeaters share only the
context token (boosted) so partial match cannot
identify targets.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
