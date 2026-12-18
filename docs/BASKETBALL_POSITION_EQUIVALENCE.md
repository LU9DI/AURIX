# Basketball position equivalence (opt-in/shadow, night97)

PT-BR basketball position naming: number form
`basquete posicao 1` <-> name form
`basquete posicao armador`, both directions.
Closed declared table, 5 rows (declared rows only,
no derivation of other numbers/names):
1=armador, 2=ala armador, 3=ala, 4=ala pivo,
5=pivo.
Accents folded on input (posicao/pivo with accent
accepted), output canonical folded name tokens or
the digit. Hyphenated ala-armador / ala-pivo fold
to the same two tokens.
Naming equivalence only: the number denotes the
conventional position label; no claim about a
specific player, team, height, or tactical role
beyond that label.
Variants deliberately excluded so the map stays
unambiguous and refused, never snapped: English
terms (point/shooting guard, small/power forward,
center), centro, sexto homem, titular, reserva,
banco, and plural name forms (armadores, alas,
pivos).
Off-table refused, never snapped: numbers outside
1-5 (0, 6, 23), spelled-out numbers (um, cinco),
stray digit/number-word tokens.
Mandatory context outside span: token `basquete`,
`posicao` or `quadra` (closed 3-token list; bare
`1`, bare `armador` and `jogo 1` without a context
token refused).
Exactly one span; two spans or mixed number+name
forms refused.
Guard senses refused: futebol, volei, handebol,
camisa, preco, comprar, venda, loja, promocao,
tenis, salario, contrato, aposta (other sports,
shirt-number, commerce and contract senses where a
number/name is not position naming).
Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`basketball_position_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (number-form only / name-form
only), 3 phrasings/row/direction, n=15/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
