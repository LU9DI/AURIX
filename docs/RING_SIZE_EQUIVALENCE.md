# Ring-size equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR ring listings state size as `anel aro 18`
/ `aliança tamanho 18`, while measurement guides and
some listings state the inner circumference
`anel 58 mm` / `anel 5,8 cm`. Value and system
differ, so the AND set empties against a text written
the other way. No queued slice (nights 1-41) covers
ring size: night29 is women's clothing sizes, night41
is shoe sizes, night40 (tire pressure) only lists
`aro` among guard words it refuses. Dedupe grep
2026-12-18 over all night manifests and the night21-41
staging trees for `anel|alianca|ring_size` found no
ring-size slice (base `anel` hits are ring-topology
comments in acl/host/mobile, unrelated).

Declared closed table (never extended or snapped):
Brazilian ring size (`aro`) 8..30 maps to inner
circumference mm = aro + 40 (48..70 mm), cm = mm/10
with one decimal (4,8..7,0). Every mm/cm value is
unique across the table, so reverse lookup is exact.
Examples: `anel aro 18` = `aliança tamanho 18` =
`anel 58 mm` = `anel 5,8 cm`; `anel aro 20` =
`60 mm` = `6,0 cm`. Off-table values (`anel aro 7`,
`anel aro 31`, `47 mm`, `71 mm`, decimal `aro 18,5`)
are refused, never snapped to a neighbour. Diameter
(`diametro 18,5 mm`) is out of table — brand tables
round circ/pi differently — and refused, not guessed.
Foreign ring systems (US/UK/EU sizes) likewise
refused. Decimal comma and dot both parse for cm;
the index tokenizer splits `5,8` into `5 8`, so
rewrites use that token shape (`5 8 cm`, attached
`5 8cm`, `aro 18`, `18 aro`, `tamanho 18`, bare
`18`, `58 mm`, `58mm`, `circunferencia 58 mm`); a
`.0` cm value also rewrites in integer form
(`6 cm`, `6cm`).

Guards (context mandatory, anti-ambiguity):
- A ring context token is mandatory in the query:
  `anel`, `aneis`, `alianca`, `aliancas`. Bare
  `aro 18` / `58 mm` / `5,8 cm` untouched (`aro` is
  also a wheel rim, mm/cm are generic lengths).
  Implicit forms (`tamanho 18`, `tam 18`,
  `numero 18`, bare `18`) only ever fire with that
  ring context.
- Refused outright when present outside the matched
  span: rim/other senses (`pneu`, `bicicleta`,
  `bike`, `roda`, `carro`, `moto`, `caminhao`),
  other size systems (`tenis`, `sapato`, `calcado`,
  `roupa`, `camiseta`), other jewelry whose size
  means something else (`pulseira`, `colar`,
  `brinco`, `tornozeleira`), `diametro`,
  `polegadas`, `us`, `uk`, `eu`, `infantil`,
  `preco`, `reais`, `modelo`, `ano`, `idade`.
- Exactly one size per query; any leftover digit
  term or leftover system token (`aro`/`mm`/`cm`/
  `circunferencia`) outside the matched span refuses
  the query; leading zeros (`018`), zero, spelled
  numbers and hundredths cm (`5,85 cm`) refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `ring_size_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: `aro + 40 = mm` is the declared
Brazilian convention; some brands measure with
mandrel tolerances of half a size, and a bare
`58 mm` next to `anel` could in principle be a
pendant/chain length rather than circumference —
bounded by mandatory ring context + empty-AND +
slot cap + annotation. Diameter, foreign systems
and half sizes are refused rather than guessed.
Synthetic fixture only (mechanism, not real-corpus
quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index
(staging has no repo clone; same
search/vocabulary_report surface; re-check live
ContentIndex API on publication): aro_query (`aro N`
+ context against mm texts, n=12), mm_query (mm +
context against `aro N` texts, n=12), cm_query (cm +
context against `aro N` texts, n=12), bare_query
(`tamanho N` + context against mm texts, n=12),
correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
