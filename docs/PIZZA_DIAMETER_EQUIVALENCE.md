# Pizza diameter equivalence (opt-in/shadow, night78)

PT-BR pizza diameter code naming <-> spelled naming,
e.g. `pizza 35 cm` <-> `pizza trinta e cinco
centimetros`, both directions. Closed declared table,
6 rows: 20 cm/vinte centimetros, 25/vinte e cinco,
30/trinta, 35/trinta e cinco, 40/quarenta,
45/quarenta e cinco. Naming shorthand only: declared
rows only, no claim that any pizzeria uses these sizes
or that a size name (media/grande/familia) maps to a
diameter. Off-table refused, never snapped: 28/50 cm
or any other digit token, spelled number outside
`<word> centimetros`, mixed `trinta cm` /
`30 centimetros`, bare code/word without unit.

Mandatory pizza context outside span (closed 3-token
list: pizza, pizzaria, forno). Exactly one span; two
spans, mixed code+spelled, or stray digit/number-word
refused. Guard senses refused: tela, tv, monitor,
foto, roupa, camisa, colchao, cama, sapato, cano,
tubo, parafuso, bicicleta, aro, pneu, preco, desconto
(other diameter/size senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `pizza_diameter_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (code-form only / spelled-form
only), 3 phrasings/row/direction, n=18/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline both
directions, only-baseline=0, correct/nonsense/guard
controls identical, rescue p95 <5ms. Sign test
reported. Holdouts spent (NFCorpus, FiQA, ArguAna,
SQuAD shadow) never reused. Synthetic fixture proves
mechanism, not real corpus; promotion/default + real
consenting corpus = Lucas gates.
