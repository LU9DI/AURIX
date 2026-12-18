# Mains-voltage equivalence (opt-in/shadow, PT-BR)

Gap: Brazilian shoppers colloquially search `geladeira
110v` while catalogs label the same nominal mains class
`127v`, and `bivolt` vs `110/220v` / `127/220v` name the
same dual-voltage class with disjoint tokens, so AND
empties across notations.

Closed declared table (2 rows, no arithmetic, no snap):
- nominal-low: `110v` / `110 v` / `110 volt(s)` <->
  `127v` / `127 v` / `127 volt(s)` (colloquial BR name
  for the 127 V nominal class; search-label equivalence
  only, NOT electrical advice or a safety claim).
- bivolt: `bivolt` / `bivolt automatico` / `bi volt`
  <-> `110/220(v)` / `110v/220v` / `127/220(v)` /
  `127v/220v` (index-token forms, slash split).

Rules: appliance/electrical context mandatory outside
the span (closed list: geladeira, freezer, refrigerador,
frigobar, lavadora, secadora, microondas, forno, fogao,
cooktop, chuveiro, aquecedor, ventilador, climatizador,
condicionado, liquidificador, batedeira, cafeteira,
fritadeira, airfryer, televisao, tv, aparelho,
eletrodomestico, voltagem, tensao, tomada, secador,
chapinha, aspirador, torradeira, sanduicheira,
espremedor, processador, depurador, exaustor,
umidificador, purificador, bebedouro, adega).
Bare, off-table (115v/120v/100v/220v-alone/380v/12v/5v),
spelled-out, two-form, and leftover-digit queries are
refused, never snapped. Guard senses refused:
transformador/conversor/inversor/estabilizador/nobreak/
gerador (conversion equipment, opposite sense), fiat/
carro/moto/motocicleta/cc/cilindrada (vehicle senses of
110/127), bateria/pilha/carregador/usb/fonte (DC/low-
voltage senses), trifasico/industrial/motor/bomba.
Wrapper only: nothing wired into ContentIndex.search,
AND untouched, default byte-identical; rescue additive,
capped floor(limit*3/10) over a relaxed baseline,
annotated `mains_voltage_equivalence` +
`transformed_query`, only when AND is empty.

## Pre-registered synthetic gate (frozen before measuring)

Fixture: tiny standalone AND/relaxed index standing in
for ContentIndex (no clone in staging; pytest absent in
VM, declared, nothing installed; tests via manual
harness). Arms: colloquial_query (110 forms -> 127 docs),
nominal_query (127 forms -> 110 docs), bivolt_query
(bivolt <-> 110/220v and 127/220v docs), each pair x 6
contexts (geladeira, freezer, microondas, chuveiro,
ventilador, cafeteira); correct (same-notation docs),
nonsense, guard controls.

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
