# Guitar string gauge equivalence (opt-in/shadow, night81)

PT-BR guitar string gauge code naming <-> spelled
naming, e.g. `corda 010` <-> `corda zero dez`,
`encordoamento guitarra 009` <-> `encordoamento
guitarra zero nove`, both directions. Closed declared
table, 7 rows: 008/zero oito, 009/zero nove, 010/zero
dez, 011/zero onze, 012/zero doze, 013/zero treze,
014/zero quatorze. Naming shorthand only: declared
rows only, no claim about tension, timbre, playability,
instrument fit or any product. Off-table refused, never
snapped: 007/015/016 or any other digit token (incl.
set ranges like 010-046), mixed `zero 10` / `0 dez`,
variant `zero catorze`, stray number-word (um..quinze)
or bare `zero`.

Mandatory string context outside span (closed 5-token
list: corda, cordas, encordoamento, violao, guitarra).
Exactly one span; two spans, mixed code+spelled, or
stray digit/number-word refused. Guard senses refused:
arma, espingarda, municao, tiro, preco, desconto,
telefone, celular (firearm/commerce/phone senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `guitar_string_gauge_equivalence`+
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
