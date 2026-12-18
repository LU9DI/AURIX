# Age-rating equivalence (opt-in/shadow, night76)

PT-BR classificacao indicativa code naming <-> spelled
naming, e.g. `filme classificacao 12` <-> `filme
classificacao doze anos`, both directions. Closed
declared table, 6 rows: l/livre, 10/dez anos,
12/doze anos, 14/quatorze anos (input variant
`catorze anos` accepted, canonical output quatorze),
16/dezesseis anos, 18/dezoito anos. Naming shorthand
only: no legal, eligibility, content or enforcement
claim. Off-table refused, never snapped: codes
8/11/13/15/17/20 or any other digit token, spelled
number without `anos`, stray `anos` (so `12 anos`
under-fires by design), plural `livres`.

Mandatory rating context outside span (closed 10-token
list: classificacao, indicativa, filme, serie, cinema,
streaming, audiovisual, exibicao, tela, catalogo).
Exactly one span; two spans, mixed code+spelled, or
stray spelled-number/`anos` refused. Guard senses
refused: concurso, vestibular, campeonato, futebol,
tabela, exame, nota (other `classificacao` senses),
ingresso, bilheteria, comprar, preco (commerce),
aniversario, idade, escola, emprego (age/other).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `age_rating_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (code-form only / spelled-form
only), 3 phrasings/row/direction, n=18/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline both
directions, only-baseline=0, correct/nonsense/guard
controls identical, rescue p95 <5ms. Sign test
reported. Holdouts spent (NFCorpus, FiQA, ArguAna,
SQuAD shadow) never reused. Synthetic fixture proves
mechanism, not real corpus; promotion/default + real
consenting corpus = Lucas gates.
