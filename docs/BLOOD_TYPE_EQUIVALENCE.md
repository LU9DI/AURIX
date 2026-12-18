# Blood type equivalence (opt-in/shadow, night74)

PT-BR blood-type (ABO/Rh) naming by extenso <-> symbol,
e.g. `sangue o positivo` <-> `sangue o+`, both
directions. Closed declared table, 8 rows:
a positivo/a+, a negativo/a-, b positivo/b+,
b negativo/b-, ab positivo/ab+, ab negativo/ab-,
o positivo/o+, o negativo/o-. Naming only: no
compatibility, donation-eligibility or medical claim.
Off-table refused, never snapped: c positivo, a pos,
a neg, a neutro, rh positivo alone (no ABO group),
o++.

Mandatory blood context outside span (closed 15-token
list: sangue, sanguineo, sanguinea, tipo, grupo, rh,
fator, doacao, doador, doadora, hemocentro,
transfusao, bolsa, compatibilidade, compativel). Exactly one blood-type span;
two spans, mixed symbol+extenso, stray
positivo/negativo, or any digit refused. Guard senses
refused: nota, prova, escola, boletim (grade a+),
gravidez, covid, teste (test positivo), bateria,
pilha, polo, terminal (battery polarity), saldo,
pensamento, atitude (positivo as attitude/balance).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `blood_type_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (extenso-form only / symbol-form
only), 3 phrasings/row/direction, n=24/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline both
directions, only-baseline=0, correct/nonsense/guard
controls identical, rescue p95 <5ms. Sign test
reported. Holdouts spent (NFCorpus, FiQA, ArguAna,
SQuAD shadow) never reused. Synthetic fixture proves
mechanism, not real corpus; promotion/default + real
consenting corpus = Lucas gates.
