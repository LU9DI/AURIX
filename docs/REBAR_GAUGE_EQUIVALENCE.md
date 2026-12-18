# Rebar gauge equivalence (opt-in/shadow, night87)

PT-BR rebar (vergalhao) nominal diameter naming:
metric mm form <-> inch-fraction trade form, e.g.
`vergalhao 10 mm` / `vergalhao 10mm` <->
`vergalhao 3/8 polegada`, both directions.
Closed declared table, 7 rows (BR trade naming,
declared rows only, no arithmetic conversion):
6,3 mm = 1/4 polegada, 8 mm = 5/16 polegada,
10 mm = 3/8 polegada, 12,5 mm = 1/2 polegada,
16 mm = 5/8 polegada, 20 mm = 3/4 polegada,
25 mm = 1 polegada. Decimal dot accepted as same
declared row (6.3, 12.5); fraction unit polegada/
polegadas/pol. Naming shorthand only: no claim
about structural suitability, strength, grade,
safety, compliance or any product.
Off-table refused, never snapped: other mm values
(9, 11, 14, 22, 32 mm, 6,30), other fractions
(1/3, 7/8, 2/4, 3/8 without unit), bare numbers,
stray digit/number-word tokens.

Mandatory rebar context outside span (closed 9-token
list: vergalhao, vergalhoes, ferro, ferros, barra,
barras, aco, armadura, ferragem). Exactly one span;
two spans or mixed mm+fraction refused.
Guard senses refused: preco, desconto, telefone,
celular, camisa, camiseta, calca, roupa, tenis,
sapato, cano, tubo, pvc, madeira, parafuso
(commerce/phone/clothing/shoe and other-trade senses
where mm/fraction naming is not rebar).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`rebar_gauge_equivalence`+`transformed_query`, only
when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (mm-form only / fraction-form
only), 3 phrasings/row/direction, n=21/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
