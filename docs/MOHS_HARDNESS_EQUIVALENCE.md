# Mohs hardness equivalence (opt-in/shadow, night90)

PT-BR Mohs scale naming: reference-mineral form
`dureza mohs quartzo` <-> scale-number form
`dureza mohs 7`, both directions.
Closed declared table, 10 rows (declared rows only,
no derivation of other minerals/values):
talco = 1, gipsita = 2, calcita = 3, fluorita = 4,
apatita = 5, ortoclasio = 6, quartzo = 7,
topazio = 8, corindo = 9, diamante = 10.
Accents folded on input, output canonical folded
mineral name / bare integer. Naming shorthand only:
no claim about any specimen, gem, product, scratch
test or material property beyond the scale naming.
Aliases deliberately excluded so the map stays
unambiguous (gesso, feldspato, safira, rubi and
other non-reference minerals are refused, never
snapped to a table row).
Off-table refused, never snapped: other minerals
(ametista, esmeralda, granada), other values
(0, 11), fractional values (7,5 / 7.5 — tokenizes
to two spans), spelled-out numbers (sete), stray
digit/number-word tokens.

Mandatory context outside span: the token `mohs`
(closed 1-token list; bare `quartzo` / bare `7` /
`dureza quartzo` without `mohs` refused).
Exactly one span; two spans or mixed
mineral+number forms refused.
Guard senses refused: preco, desconto, joia, joias,
anel, brinco, colar, pulseira, pingente, ouro,
prata, quilate, quilates, gema, gemas, comprar,
venda, loja, cosmetico, unha, unhas, cabelo, pele,
relogio (commerce/jewelry/cosmetic/watch senses
where a mineral name is not Mohs scale naming).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`mohs_hardness_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (mineral-form only /
number-form only), 3 phrasings/row/direction,
n=30/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
