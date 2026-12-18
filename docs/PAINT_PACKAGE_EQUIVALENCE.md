# Paint-package equivalence (opt-in/shadow)

Gap: PT-BR catalog texts name the same paint
package by trade name or by volume with different
tokens: `tinta galao` and `tinta 3,6 litros` are
one declared class; likewise `tinta quartinho` /
`tinta 0,9 litro` / `tinta 900 ml` and
`tinta lata` / `tinta 18 litros`. AND empties
across notations.

Closed declared table (BR paint trade convention,
no snap, no arithmetic conversion):
`quartinho` <-> `0,9 litro`/`0,9 litros`/`0,9l`/
`900 ml`/`900 mililitros`;
`galao` <-> `3,6 litro`/`3,6 litros`/`3,6l`/
`3600 ml`;
`lata` <-> `18 litro`/`18 litros`/`18l`/`18 l`/
`18000 ml`.
Context token mandatory outside the matched span:
tinta/pintura/esmalte/verniz/acrilica/latex; bare
`galao` or `3,6 litros` refused
(shadow-conservative).
Off-table `tinta 5 litros`, `tinta 3 litros`,
`tinta 1 litro`, `tinta 20 litros`, spelled-out
volumes, two packages in one query, and leftover
digit terms refused, never snapped to the
nearest row.
Guard senses refused: agua/combustivel/gasolina/
diesel/cerveja/refrigerante/oleo/leite (other
galao/lata contents), spray/aerossol (aerosol
can, other volume), solvente/thinner/aguarras
(thinners, other trade sizes),
rendimento/cobertura (coverage, not package).
Nothing wired into ContentIndex.search; working
AND query untouched; rescue additive capped
floor(limit*3/10), annotated
`paint_package_equivalence` + `transformed_query`,
only when AND is empty. Default byte-identical
(candidates="relaxed", ranking "current", BM25
opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms trade_query/numeric_query/ml_query, n=18
each (3 rows x 6 contexts tinta / pintura /
esmalte / verniz / acrilica / latex): Recall@10
delta >= +0.50, sign p < 0.01, only-baseline = 0.
Controls correct/nonsense/guard identical to
baseline. Rescue p95 < 80 ms. No holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched);
promotion to default = Lucas gate (real
consenting corpus + decision).
