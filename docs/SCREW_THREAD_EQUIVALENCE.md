# Metric screw thread equivalence (opt-in/shadow, PT-BR)

Gap: Brazilian shoppers search fasteners by metric
thread designation (`parafuso M6`, `porca M8`) while
catalogs label the same nominal diameter in millimetres
(`parafuso 6mm`, `porca 8 mm`), and vice versa, with
disjoint tokens, so AND empties across notations. The
M-number IS the nominal major diameter in mm by
definition (ISO metric thread), so the equivalence is
exact, not a size-range approximation.

Closed declared table (7 rows, no arithmetic, no snap;
index-token forms; `m N` spaced and `N milimetro(s)`
forms included):
- `M3` / `m 3` <-> `3mm` / `3 mm` / `3 milimetro(s)`
- `M4` / `m 4` <-> `4mm` / `4 mm` / `4 milimetro(s)`
- `M5` / `m 5` <-> `5mm` / `5 mm` / `5 milimetro(s)`
- `M6` / `m 6` <-> `6mm` / `6 mm` / `6 milimetro(s)`
- `M8` / `m 8` <-> `8mm` / `8 mm` / `8 milimetro(s)`
- `M10` / `m 10` <-> `10mm` / `10 mm` / `10 milimetro(s)`
- `M12` / `m 12` <-> `12mm` / `12 mm` / `12 milimetro(s)`
M2 and below (electronics micro-screws) and M14 and
above (automotive/structural, pitch-critical) are
deliberately excluded; M7/M9/M11 (rare, non-preferred)
are refused, never snapped to a neighbour. Inch/gauge
forms (`1/4`, `#8`) refused (not in table).

Rules: fastener context mandatory outside the span
(closed list: parafuso, parafusos, porca, porcas,
rosca, roscado, roscada, allen, sextavado,
prisioneiro). Bare, off-table (M2, M7, M9, M11, M14,
7mm, 14mm), spelled-out (m seis, seis mm), two-form,
and leftover-digit queries are refused, never snapped;
that includes pitch/length queries (`parafuso m6x10`,
`parafuso m6 20mm`), which under-fire by design.
Guard senses refused: carro/bmw/automotivo/motor
(M6-the-car and engine fasteners), madeira/chipboard/
drywall/gesso/autobrocante (gauge-numbered wood/drywall
screws, not metric thread), cano/tubo/pvc/dn (pipe
thread, night49's domain), fio/cabo/awg (wire gauge),
pneu/aro/roda, bicicleta/bike, camiseta/camisa/calca/
roupa/tamanho (letter sizes), papel/folha.
Wrapper only: nothing wired into ContentIndex.search,
AND untouched, default byte-identical; rescue additive,
capped floor(limit*3/10) over a relaxed baseline,
annotated `screw_thread_equivalence` +
`transformed_query`, only when AND is empty.

## Pre-registered synthetic gate (frozen before measuring)

Fixture: tiny standalone AND/relaxed index standing in
for ContentIndex (no clone in staging; pytest absent in
VM, declared, nothing installed; tests via manual
harness). Arms: metric_query (7 M forms -> mm docs),
mm_query (7 mm forms -> M docs), each row x 4 contexts
(parafuso, porca, rosca, allen); correct (same-notation
docs), nonsense, guard controls.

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
