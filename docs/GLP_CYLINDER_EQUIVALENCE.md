# GLP cylinder code/mass equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR cooking-gas listings name the same GLP
cylinder by its commercial code (`botijao p13`,
`gas p45`) or by its nominal fill mass (`botijao
13 kg`, `13 quilos`, `45kg`). Code and mass share no
value/system token, so the AND set empties against a
text written the other way. No queued slice covers it:
dedupe grep 2026-12-18 over all
`aurix-night*/MANIFEST*.md` (nights 3,5,6,8-45 present)
for `botij|glp` found no match; the compound/unitconv
staging dirs carry no manifest. Closest neighbours are
distinct: cattle arroba night44 (animal weight), land
area night45, battery and wire gauge (other hardware
codes, no GLP). Live GitHub main was NOT re-checked
this run; re-dedupe against live main is mandatory
before publication.

Declared closed table (subset, never extended or
snapped): 6 rows, code number = nominal kg of GLP:
P5=5, P8=8, P13=13, P20=20, P45=45, P90=90. Other
real-world codes (e.g. P2 camping, P7) are deliberately
NOT declared and are refused, never snapped to a
neighbour row. Accepted shapes: `p13`, `p 13`
(tokenizer splits `p-13`), `13 kg`, `13kg`,
`13 quilos`, `13 quilogramas`. Off-table values
(`p7`, `p10`, `10 kg`, `15 quilos`), decimals
(`13,5 kg`), leading zeros (`p013`, `013 kg`), zero
and spelled numbers (`treze quilos`) refused.

Guards (context mandatory, anti-ambiguity):
- A GLP context token is mandatory in the query:
  `botijao`, `gas`, `glp`, `vasilhame`, `cozinha`.
  Bare `p13` (page/model/code senses) and bare
  `13 kg` (any weight) are untouched.
- Refused outright when present outside the matched
  span: other gases/uses (`oxigenio`, `acetileno`,
  `helio`, `nitrogenio`, `argonio`, `co2`, `solda`,
  `medicinal`, `industrial`, `camping`, `lampiao`,
  `fogareiro`), other mass systems (`gramas`, `g`,
  `libras`, `tonelada`, `litros`), price sense
  (`preco`, `reais`, `aluguel`).
- Exactly one cylinder expression per query; any
  leftover digit term or leftover system token (`p`,
  `kg`, `quilos`, `quilogramas`) outside the matched
  span refuses the query.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated `glp_cylinder_equivalence`
  + `transformed_query`, only when AND is empty.
  Default byte-identical.

Honest limitations: nominal code/mass identity only;
the code number is the nominal fill mass, not the
total cylinder weight, and a mass text about something
else that still carries a context token (e.g. `cozinha
13 kg` of food) can be rescued against a `p13` query —
hence opt-in/shadow. Undeclared codes (P2/P7) and
off-table masses are refused by design, so coverage is
partial. Synthetic fixture only (mechanism, not
real-corpus quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on publication):
code_query (`pN` + context against `N kg` texts,
n=12), mass_query (`N kg` + context against `pN`
texts, n=12), spaced_code_query (`p N` + context
against `Nkg` texts, n=12), quilos_query (`N quilos`
+ context against `pN` texts, n=12), correct,
nonsense, guard. Repeaters share only the context
token (boosted) so partial match cannot identify
targets.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
