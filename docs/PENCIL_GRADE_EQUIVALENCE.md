# Pencil grade equivalence (opt-in/shadow, night80)

PT-BR graphite pencil grade code naming <-> spelled
naming, e.g. `lapis 2b` <-> `lapis dois be`,
`lapis hb` <-> `lapis aga be`, both directions.
Closed declared table, 8 rows: 2h/dois aga, h/aga,
f/efe, hb/aga be, b/be, 2b/dois be, 4b/quatro be,
6b/seis be. Naming shorthand only: declared rows
only, no claim about hardness, darkness, quality or
any product. Off-table refused, never snapped:
3b/8b/9h or any other digit token, mixed `dois b` /
`2 be` / `aga b`, stray number-word or letter-name.

Mandatory pencil context outside span (closed 5-token
list: lapis, grafite, desenho, esboco, lapiseira).
Exactly one span; two spans, mixed code+spelled, or
stray digit/number-word/letter-name refused. Guard
senses refused: vitamina, hepatite, suplemento,
exame, sangue, tipo, preco, desconto (vitamin-B /
hepatitis-B / blood-type / commerce senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `pencil_grade_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (code-form only / spelled-form
only), 3 phrasings/row/direction, n=24/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline both
directions, only-baseline=0, correct/nonsense/guard
controls identical, rescue p95 <5ms. Sign test
reported. Holdouts spent (NFCorpus, FiQA, ArguAna,
SQuAD shadow) never reused. Synthetic fixture proves
mechanism, not real corpus; promotion/default + real
consenting corpus = Lucas gates.
