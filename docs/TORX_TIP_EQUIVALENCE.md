# Torx tip equivalence (opt-in/shadow, night86)

PT-BR Torx screwdriver-tip size code naming <->
spelled naming, e.g. `chave t25` <->
`chave torx vinte e cinco`, `ponta t10` <->
`ponta torx dez`, both directions.
Closed declared table, 8 rows:
t10/torx dez, t15/torx quinze, t20/torx vinte,
t25/torx vinte e cinco, t27/torx vinte e sete,
t30/torx trinta, t40/torx quarenta,
t50/torx cinquenta.
Naming shorthand only: declared rows only, no claim
about screw/fastener compatibility, torque, tool
quality, safety or any product. Torx is used here
purely as the spelled naming token in the table.
Off-table refused, never snapped: t8/t35/t45/t55 or
any other digit token (incl. split `t 25`,
`torx 25`, bare `t`, `t25x`), spelled off-table
(torx oito, torx trinta e cinco), stray number-word
(zero..mil), bare `torx`.

Mandatory tool context outside span (closed 10-token
list: chave, chaves, parafuso, parafusos,
parafusadeira, parafusadeiras, ponta, pontas, bit,
bits). Exactly one span; two spans, mixed
code+spelled, or stray digit/number-word refused.
Guard senses refused: preco, desconto, telefone,
celular, camisa, camiseta, calca, roupa, tenis,
sapato (commerce/phone/clothing/shoe senses, where
a t-number is a size or model, not a tip).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`torx_tip_equivalence`+`transformed_query`, only
when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (code-form only / spelled-form
only), 3 phrasings/row/direction, n=24/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
