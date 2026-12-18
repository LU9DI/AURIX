# Circuit breaker current equivalence (opt-in/shadow, night84)

PT-BR circuit breaker rated-current code naming <->
spelled naming, e.g. `disjuntor 20a` <->
`disjuntor vinte amperes`, `disjuntor bipolar 32a` <->
`disjuntor bipolar trinta e dois amperes`, both
directions. Closed declared table, 8 rows:
10a/dez amperes, 16a/dezesseis amperes,
20a/vinte amperes, 25a/vinte e cinco amperes,
32a/trinta e dois amperes, 40a/quarenta amperes,
50a/cinquenta amperes, 63a/sessenta e tres amperes.
Naming shorthand only: declared rows only, no claim
about trip curve, breaking capacity, pole count,
wiring adequacy, safety or any product. Off-table
refused, never snapped: 6a/15a/30a/70a/100a or any
other digit token (incl. split `20 a`, bare `20`,
`20amperes`), spelled off-table (quinze amperes,
trinta amperes, cem amperes), stray number-word
(um..mil), bare `amperes`/`a`.

Mandatory breaker context outside span (closed 6-token
list: disjuntor, disjuntores, din, unipolar, bipolar,
tripolar). Exactly one span; two spans, mixed
code+spelled, or stray digit/number-word refused.
Guard senses refused: preco, desconto, telefone,
celular, tomada, bateria, carregador, fusivel, rele
(commerce/phone/outlet/battery/charger/fuse/relay
senses; `tomada 20a` is a different device).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `circuit_breaker_current_equivalence`+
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
