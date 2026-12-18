# Land-area alqueire/hectare equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR rural listings state land area in alqueires
(`fazenda 10 alqueires paulista`), while technical texts
state the same area in hectares (`fazenda 24,2 hectares` /
`24,2 ha`). Value and system differ, so the AND set
empties against a text written the other way. No queued
slice covers it: dedupe grep 2026-12-18 over all
`aurix-night*/MANIFEST*.md` (nights 3,5,6,8-44 present)
for `alqueire` found only night39 (engine power) listing
hectare/alqueire as explicitly left for a future slice.
Closest neighbours distinct: arroba night44 (weight),
culinaria (volume), coletivo (count). Live GitHub main
was NOT re-checked this run; re-dedupe against live main
is mandatory before publication.

Declared closed table (never extended or snapped):
24 rows. 1 alqueire paulista = 2,42 ha exact
(24.200 m2); 1 alqueire mineiro = 4,84 ha exact
(48.400 m2). Paulista alqueires -> ha: 1=2,42; 2=4,84;
3=7,26; 4=9,68; 5=12,1; 10=24,2; 15=36,3; 20=48,4;
25=60,5; 30=72,6; 50=121; 100=242. Mineiro: 1=4,84;
2=9,68; 3=14,52; 4=19,36; 5=24,2; 10=48,4; 15=72,6;
20=96,8; 25=121; 30=145,2; 50=242; 100=484.
Accepted shapes: `10 alqueires paulista`,
`1 alqueire mineiro`, `10alqueires paulista`,
`24,2 hectares`, `24,2 ha`, `24 2ha` (tokenizer splits
the decimal comma), `484 ha`, `484ha`, and the
two-decimal spelling of one-decimal values (`12,10 ha`).
Bare `10 alqueires` is REFUSED: without the qualifier
the value is regionally ambiguous (paulista vs mineiro
differ 2x) and is never guessed. Other regional
qualifiers (`goiano`, `baiano`, `nortista`) are refused,
never snapped to mineiro/paulista. Reverse hectare ->
alqueire fires only for the 10 hectare values unique to
one row (2,42; 7,26; 12,1; 36,3; 60,5 paulista-side;
14,52; 19,36; 96,8; 145,2; 484 mineiro-side); colliding
hectare values (4,84; 9,68; 24,2; 48,4; 72,6; 121; 242,
each reachable from both qualifiers) are refused in
reverse as ambiguous. Off-table values (`7 alqueires
paulista`, `2,5 alqueires paulista`, `30 ha`, `24,3 ha`)
refused, never snapped.

Guards (context mandatory, anti-ambiguity):
- A rural-land context token is mandatory in the query:
  `fazenda`, `sitio`, `chacara`, `terra`, `terras`,
  `propriedade`, `rural`, `imovel`. Bare area untouched;
  no bare/implicit number form.
- Refused outright when present outside the matched
  span: other area systems (`acre`, `acres`, `tarefa`,
  `tarefas`, `metro`, `metros`, `m2`), undeclared
  qualifiers (`goiano`, `baiano`, `nortista`), price
  sense (`preco`, `reais`, `aluguel`).
- Exactly one area per query; any leftover digit term
  or leftover system/qualifier token (`alqueire(s)`,
  `hectare(s)`, `ha`, `paulista`, `mineiro`) outside the
  matched span refuses the query; leading zeros, zero
  and spelled numbers refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated `land_area_equivalence`
  + `transformed_query`, only when AND is empty.
  Default byte-identical.

Honest limitations: nominal unit identities only; a
hectare text for a non-rural area that still carries a
context token (e.g. `imovel`) can be rescued against an
alqueire query — hence opt-in/shadow. Half alqueires
and most round hectare values are off-table/ambiguous
and refused by design, so recall coverage is partial.
Synthetic fixture only (mechanism, not real-corpus
quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on publication):
paulista_query (`N alqueires paulista` + context against
hectare texts, n=12), mineiro_query (n=12),
hectare_query (unique-value `H hectares` + context
against alqueire texts, n=10), attached_query
(`Nalqueires paulista` + context against hectare texts,
n=12), correct, nonsense, guard. Repeaters share only
the context token (boosted) so partial match cannot
identify targets.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
