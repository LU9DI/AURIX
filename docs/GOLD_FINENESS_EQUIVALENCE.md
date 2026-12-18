# Gold fineness equivalence (opt-in/shadow)

Gap: PT-BR gold texts name the same purity with
different tokens: `ouro 18k`, `ouro 18 quilates`,
`ouro 750`, `ouro 750 milesimos`. AND empties across
notations (18k vs 750 vs quilates).

Closed declared table (karat <-> fineness per mille,
no snap): 10k<->417, 14k<->585, 18k<->750,
22k<->916, 24k<->999. Forms per row: `Nk`, `N k`,
`N kt`, `N quilate`, `N quilates`, `FFF`,
`FFF milesimos`. Context token `ouro` mandatory
outside the matched span; bare purity refused.
Off-table karats/finenesses (12k, 16k, 20k, 21k,
700, 800, 1000), bare `ouro 18` (ambiguous),
fractional karats, two purities in one query, and
leftover digit terms refused, never snapped. Guard
senses refused: folheado/banhado/chapado/bijuteria/
semijoia (plating, not solid fineness), prata/platina
(other metals), diamante/pedra/gema/ct/carat (gem
quilate is weight, not purity), meio/meia. Nothing
wired into ContentIndex.search; working AND query
untouched; rescue additive capped floor(limit*3/10),
annotated `gold_fineness_equivalence` +
`transformed_query`, only when AND is empty. Default
byte-identical (candidates="relaxed", ranking
"current", BM25 opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms k_query/quilates_query/fineness_query/
milesimos_query, n=10 each (5 rows x 2 contexts
ouro / joia ouro): Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline = 0. Controls
correct/nonsense/guard identical to baseline.
Rescue p95 < 80 ms. No holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion
to default = Lucas gate (real consenting corpus +
decision).
