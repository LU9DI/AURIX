# TV diagonal equivalence (opt-in/shadow)

Gap: PT-BR catalog texts name the same TV diagonal
in inches or in rounded centimetres with different
tokens: `tv 55 polegadas`, `tv 140 cm` are one
declared class; likewise `televisor 43 pol` /
`televisor 109 centimetros`. AND empties across
notations.

Closed declared table (manufacturer-rounded cm,
no snap, no arithmetic conversion):
`32 polegadas`/`32 pol`/`32pol` <-> `81 cm`/`81cm`/
`81 centimetros`; `43 ...` <-> `109 ...`;
`50 ...` <-> `127 ...`; `55 ...` <-> `140 ...`;
`65 ...` <-> `165 ...`; `75 ...` <-> `191 ...`
(singular `polegada`/`centimetro` also accepted).
Context token mandatory outside the matched span:
tv/televisor/televisao; bare `55 polegadas` refused
(shadow-conservative).
Off-table `40 polegadas`, `102 cm`, `49 polegadas`,
`100 cm`, unitless `tv 55`, spelled-out numbers,
two sizes in one query, and leftover digit terms
(e.g. `4k` resolution sense) refused, never snapped
to the nearest row.
Guard senses refused: suporte/parede/articulado
(mount range, not one diagonal), monitor/notebook/
celular/tablet/projetor (other screens),
largura/altura/profundidade (cabinet dimension, not
diagonal), caixa/embalagem (packaging size),
resolucao (resolution sense, night20).
Nothing wired into ContentIndex.search; working
AND query untouched; rescue additive capped
floor(limit*3/10), annotated
`tv_diagonal_equivalence` + `transformed_query`,
only when AND is empty. Default byte-identical
(candidates="relaxed", ranking "current", BM25
opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms inch_query/compact_query/cm_query, n=18
each (6 rows x 3 contexts tv / televisor /
televisao): Recall@10 delta >= +0.50, sign p < 0.01,
only-baseline = 0. Controls correct/nonsense/guard
identical to baseline. Rescue p95 < 80 ms. No
holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion to default = Lucas gate
(real consenting corpus + decision).
