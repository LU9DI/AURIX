# Beaufort wind equivalence (opt-in/shadow, night91)

PT-BR Beaufort scale naming: description form
`escala beaufort vento fresco` <-> number form
`escala beaufort 6`, both directions.
Closed declared table, 13 rows (declared rows only,
no derivation of other descriptions/values):
calmaria = 0, aragem = 1, brisa leve = 2,
brisa fraca = 3, brisa moderada = 4, brisa forte = 5,
vento fresco = 6, vento forte = 7, ventania = 8,
vendaval = 9, tempestade = 10,
tempestade violenta = 11, furacao = 12.
Accents folded on input, output canonical folded
description / bare integer. Longest match wins, so
`tempestade violenta` is row 11, never row 10 plus a
stray token. Naming shorthand only: no claim about
wind speed, sea state, damage, forecast or any real
weather event beyond the scale naming.
Partial descriptions deliberately excluded so the map
stays unambiguous (`brisa`, `vento`, `leve`, `forte`
alone are refused, never snapped to a table row);
synonyms/alternate wordings likewise refused.
Off-table refused, never snapped: other values
(13, negative values), fractional values (6,5 / 6.5
— tokenizes to two spans), spelled-out numbers
(seis), stray digit/number-word tokens.
Mandatory context outside span: the token `beaufort`
(closed 1-token list; bare `vento fresco` / bare `6` /
`escala vento fresco` without `beaufort` refused).
Exactly one span; two spans or mixed
description+number forms refused.
Guard senses refused: preco, desconto, comprar,
venda, loja, seguro, indenizacao, vitima, vitimas,
morte, ferido, feridos, dano, danos, destruicao,
evacuacao (commerce/insurance/disaster-news senses
where a description is not Beaufort scale naming).
Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`beaufort_wind_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (description-form only /
number-form only), 3 phrasings/row/direction,
n=39/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
