# Pipe nominal diameter equivalence (opt-in/shadow)

Gap: PT-BR plumbing texts name the same PVC soldavel
(cold-water) pipe size three ways with no shared token:
external mm (`cano 20 mm` / `cano 20mm`), nominal DN
(`cano dn15` / `cano dn 15`) and inches
(`cano 1/2 polegada`). AND empties across conventions.

Closed declared table (6 rows, PVC soldavel nominal
convention ONLY; sewer/esgoto sizes differ and are
refused, never snapped):

| mm | DN | inches |
|----|----|--------|
| 20 | 15 | 1/2 |
| 25 | 20 | 3/4 |
| 32 | 25 | 1 |
| 40 | 32 | 1 1/4 |
| 50 | 40 | 1 1/2 |
| 60 | 50 | 2 |

Forms per row: `NN mm`, `NNmm`, `dnNN`, `dn NN`,
inch fraction/integer + `polegada(s)`. Plumbing context
token mandatory outside the matched span
(cano/tubo/pvc/conexao/joelho/luva/hidraulico/
hidraulica). Bare sizes refused. Off-table sizes
(22 mm, dn18, 5/8 polegada), decimals, two sizes in one
query, leftover digit terms, and guard senses
(esgoto/fio/cabo/awg/tela/parafuso/rosca) refused,
never snapped. Nothing wired into ContentIndex.search;
working AND query untouched; rescue additive capped
floor(limit*3/10), annotated
`pipe_diameter_equivalence` + `transformed_query`, only
when AND is empty. Default byte-identical
(candidates="relaxed", ranking "current", BM25 opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms mm_query/dn_query/inch_query/glued_query,
n=12 each (6 rows x 2 contexts): Recall@10 delta
>= +0.50, sign p < 0.01, only-baseline = 0.
Controls correct/nonsense/guard identical to baseline.
Rescue p95 < 80 ms. No holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion to
default = Lucas gate (real consenting corpus).
