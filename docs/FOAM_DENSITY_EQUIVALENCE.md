# Foam density equivalence (opt-in/shadow, night79)

PT-BR foam density code naming <-> spelled naming,
e.g. `espuma d33` <-> `espuma densidade trinta e
tres`, both directions. Closed declared table, 7 rows:
d20/vinte, d23/vinte e tres, d26/vinte e seis,
d28/vinte e oito, d33/trinta e tres, d40/quarenta,
d45/quarenta e cinco. Naming shorthand only: declared
rows only, no claim about firmness, quality, weight
support or any product. Off-table refused, never
snapped: d30/d50 or any other digit token, mixed
`densidade 33`, spelled number without `densidade`,
bare `densidade`, stray number-word.

Mandatory foam context outside span (closed 5-token
list: espuma, colchao, travesseiro, sofa, estofado).
Exactly one span; two spans, mixed code+spelled, or
stray digit/number-word refused. Guard senses refused:
vitamina, suplemento, exame, sangue, calcio, preco,
desconto (vitamin-D / commerce senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `foam_density_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (code-form only / spelled-form
only), 3 phrasings/row/direction, n=21/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline both
directions, only-baseline=0, correct/nonsense/guard
controls identical, rescue p95 <5ms. Sign test
reported. Holdouts spent (NFCorpus, FiQA, ArguAna,
SQuAD shadow) never reused. Synthetic fixture proves
mechanism, not real corpus; promotion/default + real
consenting corpus = Lucas gates.
