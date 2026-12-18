# Engine oil viscosity equivalence (opt-in/shadow, night85)

PT-BR engine-oil SAE viscosity grade code naming <->
spelled naming, e.g. `oleo motor 5w30` <->
`oleo motor cinco w trinta`, `oleo sintetico 0w20` <->
`oleo sintetico zero w vinte`, both directions.
Closed declared table, 8 rows:
0w20/zero w vinte, 5w20/cinco w vinte,
5w30/cinco w trinta, 5w40/cinco w quarenta,
10w30/dez w trinta, 10w40/dez w quarenta,
15w40/quinze w quarenta, 20w50/vinte w cinquenta.
Naming shorthand only: declared rows only, no claim
about oil specification, approval, engine
compatibility, change interval, safety or any product.
Off-table refused, never snapped: 5w50/0w40/25w60 or
any other digit token (incl. split `5 w 30`, bare
`5w`, `w30`, `5w30w`), spelled off-table (seis w
trinta, cinco w trinta e cinco, zero w quarenta),
stray number-word (zero..mil), bare `w`.

Mandatory engine-oil context outside span (closed
8-token list: oleo, oleos, motor, motores,
lubrificante, lubrificantes, sintetico,
semissintetico). Exactly one span; two spans, mixed
code+spelled, or stray digit/number-word refused.
Guard senses refused: preco, desconto, telefone,
celular, cozinha, azeite, cabelo, pele, shampoo,
combustivel (commerce/phone/kitchen/olive-oil/hair/
skin/fuel senses; cooking or cosmetic oil is a
different sense).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `engine_oil_viscosity_equivalence`+
`transformed_query`, only when AND empty; non-empty AND
returned as-is.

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
