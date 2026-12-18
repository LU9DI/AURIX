# Resistor color-code equivalence (opt-in/shadow, night88)

PT-BR resistor naming: nominal value form
`resistor 220 ohms` <-> three-band color-code form
`resistor vermelho vermelho marrom`, both directions.
Closed declared table, 8 rows (first two bands =
significant digits, third = multiplier band, declared
rows only, no arithmetic decoding of other values):
10 ohms = marrom preto preto,
22 ohms = vermelho vermelho preto,
47 ohms = amarelo violeta preto,
100 ohms = marrom preto marrom,
220 ohms = vermelho vermelho marrom,
330 ohms = laranja laranja marrom,
470 ohms = amarelo violeta marrom,
1000 ohms = marrom preto vermelho.
Input alias roxo accepted as violeta (output canonical
violeta); value unit ohm/ohms. Naming shorthand only:
no claim about tolerance band, power rating, circuit
suitability, safety, compliance or any product.
Off-table refused, never snapped: other values
(11, 2200, 4,7 ohms, 1k), other color triples
(vermelho vermelho vermelho), 2- or 4-band sequences,
bare numbers, stray digit/number-word tokens.

Mandatory resistor context outside span (closed
2-token list: resistor, resistores). Exactly one span;
two spans or mixed value+color forms refused.
Guard senses refused: preco, desconto, telefone,
celular, tinta, roupa, camisa, camiseta, cabelo, led,
lampada, disjuntor, fusivel, tomada, bateria,
carregador (commerce/phone/paint/clothing/hair and
other-electrical senses where color/value naming is
not a resistor band code).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`resistor_color_code_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (value-form only / color-form
only), 3 phrasings/row/direction, n=24/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
