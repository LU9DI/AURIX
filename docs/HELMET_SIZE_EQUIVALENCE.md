# Motorcycle helmet size equivalence (opt-in/shadow, PT-BR)

Gap: Brazilian shoppers search motorcycle helmets by
head-circumference number (`capacete 58`) while
catalogs label the same size by letter (`capacete M`,
`capacete tamanho M`), and vice versa, with disjoint
tokens, so AND empties across notations.

Closed declared table (4 rows, no arithmetic, no snap;
index-token forms; `tamanho`/`tam` prefixed letter
forms included):
- `56` <-> `P` / `tamanho P` / `tam P`
- `58` <-> `M` / `tamanho M` / `tam M`
- `60` <-> `G` / `tamanho G` / `tam G`
- `62` <-> `GG` / `tamanho GG` / `tam GG`
Extremes `54`/`64` deliberately excluded (brand-
dependent PP/XS vs P and XG/EGG vs GG labelling);
odd numbers (55/57/59/61/63) are between sizes and
refused, never snapped to the nearest row. English
`S`/`L`/`XL` and `PP`/`XG` refused (not in table).

Rules: helmet context mandatory outside the span
(closed list: capacete, capacetes, moto, motocicleta,
motociclista, motoboy, viseira, escamoteavel). Bare,
off-table (54, 55, 57, 59, 61, 63, 64, PP, XG, S, L,
XL), spelled-out (cinquenta e oito), two-form, and
leftover-digit queries are refused, never snapped.
Guard senses refused: bicicleta/bike/ciclismo/ciclista,
skate/patins/roller, construcao/obra/epi/seguranca/
industrial, equitacao/cavalo/hipismo, escalada/
alpinismo, esqui/ski/snowboard, soldagem/soldador,
mergulho, infantil/crianca/kids (other helmet lines
with different size scales), and letter-size goods
camiseta/camisa/calca/bermuda/vestido/blusa/jaqueta/
roupa/luva/meia/cueca/sutia/tenis/sapato/bota/anel.
Wrapper only: nothing wired into ContentIndex.search,
AND untouched, default byte-identical; rescue additive,
capped floor(limit*3/10) over a relaxed baseline,
annotated `helmet_size_equivalence` +
`transformed_query`, only when AND is empty.

## Pre-registered synthetic gate (frozen before measuring)

Fixture: tiny standalone AND/relaxed index standing in
for ContentIndex (no clone in staging; pytest absent in
VM, declared, nothing installed; tests via manual
harness). Arms: numeric_query (4 numeric forms ->
letter docs), letter_query (4 letter forms -> numeric
docs), each row x 4 contexts (capacete, moto, viseira,
motociclista); correct (same-notation docs), nonsense,
guard controls.

Pass criteria, frozen before first execution:
- each rescue arm Recall@10 delta >= +0.50, sign-test
  p < 0.01, only-baseline == 0;
- correct/nonsense/guard result id lists identical to
  baseline (all cases);
- rescue p95 < 80 ms.
Holdouts NFCorpus/FiQA/ArguAna/SQuAD untouched, never
reused for tuning. Synthetic fixture proves mechanism
only; promotion/default requires a real consenting
corpus and Lucas's decision (gate). Base: LU9DI/AURIX
main 8dc1ad9 (#187) as handed off; live main not
re-checked; re-dedupe against live main is mandatory
before any publication.
