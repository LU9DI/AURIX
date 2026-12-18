# Shoe-size equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR footwear texts state adult shoe size as
`tênis tamanho 42` / `tênis 42 BR`, `tênis EU 44`
(imported listings) or by foot/insole length
`tênis 28,0 cm` / `280 mm`. Value and/or system
differ, so the AND set empties against a text written
the other way. No queued slice (nights 1-40) covers
shoe size: night29 is women's clothing sizes and
explicitly refuses footwear context (`38 = shoe`
untouched), night31 refuses `sapato`, night39 lists
`calçado|sapato` among candidates it did not choose.
Dedupe grep 2026-12-18 over all night manifests and
queued trees for `shoe_size|tamanho.*calcado` found
no shoe-size slice.

Declared closed table (never extended or snapped),
adult sizes only, one declared convention — brand
tables vary (see limitations): BR 33..45 maps to
EU = BR+2 (35..47) and foot length in cm
22,0 / 22,7 / 23,3 / 24,0 / 24,7 / 25,3 / 26,0 /
26,7 / 27,3 / 28,0 / 28,7 / 29,3 / 30,0
(mm = cm x 10 exactly: 220..300). Every cm/mm/EU
value is unique across the table, so reverse lookup
is exact. Examples: `tênis tamanho 42` = `42 BR` =
`EU 44` = `28,0 cm` = `280 mm`; `sapato 38` =
`EU 40` = `25,3 cm`. Off-table values (`tênis 32`,
`tênis 46`, `EU 48`, `28,5 cm`, `285 mm`, decimal
`42,5`) are refused, never snapped to a neighbour.
US/UK sizes are out of table (men's/women's differ)
and refused, not guessed. Decimal comma and dot
both parse for cm; the index tokenizer splits
`28,0` into `28 0`, so rewrites use that token
shape (`28 0 cm`, attached `28 0cm`, `42 br`,
`br 42`, `42br`, `eu 44`, `44eu`, `280 mm`,
`280mm`, `tamanho 42`, bare `42`); a `.0` cm value
also rewrites in integer form (`28 cm`, `28cm`).

Guards (context mandatory, anti-ambiguity):
- A footwear context token is mandatory in the
  query: `tenis`, `sapato(s)`, `calcado(s)`,
  `sandalia`, `bota(s)`, `chinelo`, `chuteira`,
  `sapatilha`, `mocassim`, `palmilha`. Bare
  `42 br` / `eu 44` / `28,0 cm` untouched (clothing
  size, generic length). Implicit-BR forms
  (`tamanho 42`, `tam 42`, `numero 42`, bare `42`)
  only ever fire with that footwear context.
- Refused outright when present outside the matched
  span: other senses/systems (`roupa`, `camiseta`,
  `blusa`, `calca`, `vestido`, `quadra`, `raquete`,
  `bola`, `jogo`, `campeonato` — tênis the sport,
  `salto`, `preco`, `reais`, `modelo`, `ano`,
  `idade`, `infantil`, `crianca`, `bebe` — child
  sizes use another scale, `us`, `uk`, `polegadas`,
  `aro`, `pneu`).
- Exactly one size per query; any leftover digit
  term or leftover system token (`br`/`eu`/`cm`/
  `mm`) outside the matched span refuses the query;
  leading zeros (`042`), zero, spelled numbers and
  hundredths cm (`28,05 cm`) refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `shoe_size_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: the BR/EU/cm table is one
declared convention; real brand tables differ by
half a size or a few mm, and some listings give
insole length instead of foot length, so real-corpus
recall is bounded and a rescue can be off by one
brand size — bounded by mandatory footwear context
+ empty-AND + slot cap + annotation. Child sizes,
US/UK and half sizes are refused rather than
guessed. Synthetic fixture only (mechanism, not
real-corpus quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index
(staging has no repo clone; same
search/vocabulary_report surface; re-check live
ContentIndex API on publication): br_query (BR +
context against EU texts, n=12), eu_query (EU +
context against BR texts, n=12), cm_query (cm +
context against BR texts, n=12), bare_query
(`tamanho N` + context against EU texts, n=12),
correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
