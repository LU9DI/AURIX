# Bike rim equivalence (opt-in/shadow, PT-BR)

Gap: Brazilian shoppers search bicycle tires/wheels by
inch rim name (`pneu aro 29`, `roda aro 27,5`) while
catalogs label the same rim by its French/ETRTO letter
designation (`pneu 700c`, `pneu 650b`), and vice versa,
with disjoint tokens, so AND empties across notations.
The pairs are exact, not approximations: 29-inch MTB
and 700c share the 622 mm bead-seat diameter, and
27.5-inch and 650b share the 584 mm bead-seat diameter
(ETRTO/ISO 5775); only tire width/volume differs.

Closed declared table (2 rows, no arithmetic, no snap;
index-token forms):
- `aro 29` / `29` / `29 polegadas` <-> `700c` / `700 c`
- `aro 27,5` / `27,5` / `27,5 polegadas` <-> `650b` /
  `650 b` (decimal comma or point tokenize identically)
Deliberately excluded/refused, never snapped: `aro 28`
(in Brazil the traditional 28-inch rim is 635 mm, NOT
700c/622, so equating them would be wrong), `aro 26`
(559 mm, no common letter designation), `aro 24`,
`aro 20`, `650c` (571 mm, a different rim), bare ETRTO
diameters (`622`, `584`), and bare `700` without `c`.

Rules: bicycle context mandatory outside the span
(closed list: bicicleta, bicicletas, bike, pneu,
pneus, roda, rodas, aro, aros, mtb). Bare (`aro 29`
alone, `700c` alone), off-table, spelled-out
(`aro vinte e nove`), two-form, and leftover-digit
queries are refused, never snapped; that includes
width-bearing catalog forms (`pneu 700x38`,
`pneu aro 29 2.10`, `pneu 57-622`), which under-fire
by design. Guard senses refused: carro/carros/moto/
motocicleta/caminhao/onibus/trator (motor-vehicle
rims, night50's domain), calibragem/pressao/psi/kpa
(tire pressure, night40), parafuso/porca/rosca
(fasteners, night60), capacete (helmet size, night59),
camiseta/camisa/calca/roupa/tamanho, papel/folha,
cano/tubo/pvc/dn, fio/cabo/awg, madeira, motor.
Wrapper only: nothing wired into ContentIndex.search,
AND untouched, default byte-identical; rescue additive,
capped floor(limit*3/10) over a relaxed baseline,
annotated `bike_rim_equivalence` + `transformed_query`,
only when AND is empty.

## Pre-registered synthetic gate (frozen before measuring)

Fixture: tiny standalone AND/relaxed index standing in
for ContentIndex (no clone in staging; pytest absent in
VM, declared, nothing installed; tests via manual
harness). Arms: inch_query (6 inch forms -> letter
docs), letter_query (4 letter forms -> inch docs),
each x 4 contexts (pneu, bicicleta, roda, mtb);
correct (same-notation docs), nonsense, guard controls.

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
