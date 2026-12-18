# CEFR level equivalence (opt-in/shadow, night92)

PT-BR CEFR (Quadro Europeu Comum) level naming:
description form `ingles cefr intermediario` <->
code form `ingles cefr b1`, both directions.
Closed declared table, 6 rows (declared rows only,
no derivation of other descriptions/codes):
iniciante = a1, elementar = a2,
intermediario = b1, intermediario avancado = b2,
avancado = c1, proficiencia = c2.
Accents folded on input, output canonical folded
description / bare lowercase code. Longest match
wins, so `intermediario avancado` is row b2, never
b1 plus a stray token, and bare `avancado` is c1.
Naming shorthand only: no claim about actual
proficiency, exam result, course quality or
certification of any person/course.
Synonyms/alternate wordings deliberately excluded
so the map stays unambiguous (`basico`, `fluente`,
`nativo`, `pre-intermediario` refused, never
snapped to a table row).
Off-table refused, never snapped: other codes
(a3, b0, c3, d1), bare letters (a/b/c), bare digits
(1/2), split codes (a 1 / a-1), spelled-out numbers
(um/dois), stray digit/number-word tokens.
Mandatory context outside span: the token `cefr`
(closed 1-token list; bare `intermediario` / bare
`b1` / `ingles intermediario` without `cefr`
refused).
Exactly one span; two spans or mixed
description+code forms refused.
Guard senses refused: preco, desconto, comprar,
venda, loja, matricula, mensalidade, promocao
(commerce/enrollment senses where a level word is
course marketing, not CEFR naming).
Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`cefr_level_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (description-form only /
code-form only), 3 phrasings/row/direction,
n=18/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
