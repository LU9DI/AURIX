# CNH category equivalence (opt-in/shadow, night75)

PT-BR driving-licence (CNH) category naming <->
vehicle naming, e.g. `cnh categoria b` <-> `cnh
automovel`, both directions. Closed declared table,
6 rows: categoria acc/ciclomotor, categoria
a/motocicleta, categoria b/automovel, categoria
c/caminhao, categoria d/onibus, categoria e/carreta.
Naming shorthand only: no eligibility, vehicle-weight,
passenger, legal or Detran claim. Off-table refused,
never snapped: categoria f, categoria ab (combined),
categoria g, plurals (motocicletas, automoveis,
caminhoes, carretas, ciclomotores), bare letter
without `categoria` (article `a` ambiguity).

Mandatory licence context outside span (closed
10-token list: cnh, habilitacao, carteira, motorista,
condutor, condutora, detran, dirigir, direcao,
habilitado). Exactly one span; two spans, mixed
category+vehicle, stray `categoria`, or any digit
refused. Guard senses refused: comprar, compra,
aluguel, alugar, preco, venda, vender, loja,
concessionaria, pneu, capacete, oficina, mecanico
(vehicle commerce/maintenance), futebol, campeonato,
filme, hotel (other `categoria` senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `cnh_category_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (vehicle-form only / category-form
only), 3 phrasings/row/direction, n=18/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline both
directions, only-baseline=0, correct/nonsense/guard
controls identical, rescue p95 <5ms. Sign test
reported. Holdouts spent (NFCorpus, FiQA, ArguAna,
SQuAD shadow) never reused. Synthetic fixture proves
mechanism, not real corpus; promotion/default + real
consenting corpus = Lucas gates.
