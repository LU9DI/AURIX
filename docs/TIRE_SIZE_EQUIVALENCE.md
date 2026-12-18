# Tire size equivalence (opt-in/shadow)

Gap: PT-BR passenger-car tire texts name the same size
with different tokenizations: `pneu 175/65 R14`,
`pneu 175/65R14`, `pneu 175/65-14` (or spaced
`175 65 14`), `pneu 175/65 aro 14`, `pneu 175 65 r 14`.
AND empties across notations (r14 vs 14 vs aro 14).

Declared convention (passenger car only, no snap):
width 135-335 mm in steps of 5, profile 25-85 in steps
of 5, rim 12-24 inches integer. Forms per size:
`WWW PP rNN`, `WWW PPrNN`, `WWW PP NN`,
`WWW PP aro NN`, `WWW PP r NN`, glued `WWWPPPrNN`.
Context token mandatory outside the matched span
(pneu/pneus). Bare sizes refused. Off-range/off-step
sizes (173/65 R14, 175/63 R14, 175/65 R25), decimals
(22.5 truck), two sizes in one query, leftover digit
terms, and guard senses (moto/motocicleta/bicicleta/
caminhao/onibus/trator/agricola/calibragem/pressao/
psi/kpa -- motorcycle/truck notations and the night40
pressure sense differ) refused, never snapped. Load/
speed suffixes (e.g. 82T) are leftover digit terms and
refused in this slice. Nothing wired into
ContentIndex.search; working AND query untouched;
rescue additive capped floor(limit*3/10), annotated
`tire_size_equivalence` + `transformed_query`, only
when AND is empty. Default byte-identical
(candidates="relaxed", ranking "current", BM25 opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms r_query/aro_query/plain_query/glued_query,
n=12 each (6 sizes x 2 contexts pneu/pneus):
Recall@10 delta >= +0.50, sign p < 0.01,
only-baseline = 0. Controls correct/nonsense/guard
identical to baseline. Rescue p95 < 80 ms. No holdout
spent (NFCorpus/FiQA/ArguAna/SQuAD untouched);
promotion to default = Lucas gate (real consenting
corpus + decision).
