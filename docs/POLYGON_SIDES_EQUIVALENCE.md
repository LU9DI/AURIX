# Polygon sides equivalence (opt-in/shadow, night96)

PT-BR polygon naming: side-count form
`poligono 5 lados` <-> name form
`poligono pentagono`, both directions.
Closed declared table, 8 rows (declared rows only,
no derivation of other side counts/names):
3=triangulo, 4=quadrilatero, 5=pentagono,
6=hexagono, 7=heptagono, 8=octogono,
9=eneagono, 10=decagono.
Accents folded on input (triangulo/poligono with
accent accepted), output canonical folded name
token or `<n> lados`.
Naming equivalence only: the name denotes a polygon
with that many sides; no claim about regularity,
angles, area, or any specific subtype (a
quadrilatero is not asserted to be a quadrado).
Variants/subtypes deliberately excluded so the map
stays unambiguous and refused, never snapped:
quadrado, retangulo, losango, trapezio, circulo,
lado, vertice, vertices, angulo, angulos, and
plural name forms (triangulos, pentagonos, etc.).
Off-table refused, never snapped: side counts
outside 3-10 (1, 2, 11, 12 lados), bare `lados`,
spelled-out numbers (cinco lados), stray
digit/number-word tokens.
Mandatory context outside span: token `poligono`,
`figura` or `geometria` (closed 3-token list; bare
`5 lados`, bare `pentagono` and `desenho 5 lados`
without a context token refused).
Exactly one span; two spans or mixed
count+name forms refused.
Guard senses refused: preco, desconto, comprar,
venda, loja, promocao, placa, sinalizacao, eua,
washington, predio (commerce, traffic-sign and
building senses where a polygon name is not
geometry naming).
Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`polygon_sides_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (side-count-form only /
name-form only), 3 phrasings/row/direction,
n=24/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
