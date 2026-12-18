# Fishing hook size equivalence (opt-in/shadow, night83)

PT-BR fishing hook size code naming <-> spelled naming,
e.g. `anzol pesca n6` <-> `anzol pesca numero seis`,
`anzol n10` <-> `anzol numero dez`, both directions.
Closed declared table, 7 rows: n2/numero dois,
n4/numero quatro, n6/numero seis, n8/numero oito,
n10/numero dez, n12/numero doze, n14/numero quatorze.
Naming shorthand only: declared rows only, no claim
about hook strength, species fit, bait, material or
any product. Off-table refused, never snapped:
n1/n3/n5/n7/n9/n16 or any other digit token (incl.
slash sizes like 2/0, split `n 6`, bare `6`), spelled
off-table (numero um/tres/cinco/sete/nove), stray
number-word (um..quinze), bare `numero`/`n`.

Mandatory fishing context outside span (closed 4-token
list: anzol, anzois, pesca, pescaria). Exactly one
span; two spans, mixed code+spelled, or stray
digit/number-word refused. Guard senses refused:
preco, desconto, telefone, celular, tatuagem,
piercing, seringa, vacina (commerce/phone/tattoo/
medical senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `fishing_hook_size_equivalence`+
`transformed_query`, only when AND empty; non-empty AND
returned as-is.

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
