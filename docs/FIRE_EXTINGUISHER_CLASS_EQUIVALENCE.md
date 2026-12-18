# Fire-extinguisher class equivalence (opt-in/shadow, night95)

PT-BR fire-extinguisher (extintor de incendio)
naming: class-letter form `extintor classe b` <->
material form `extintor inflamaveis`, both
directions.
Closed declared table, 5 rows (declared rows only,
no derivation of other classes/materials):
a=solidos, b=inflamaveis, c=eletricos,
d=metais, k=gorduras.
Accents folded on input (solidos/inflamaveis/
eletricos/incendio with accent accepted), output
canonical folded material token or `classe <letter>`.
Naming shorthand only: the material token is a
one-word shorthand for the class's material family,
not a claim about full official wording, agent
choice, or which extinguisher to use in any real
fire (no fire-safety guidance).
Variants deliberately excluded so the map stays
unambiguous and refused, never snapped: solido,
inflamavel, eletrico, metal, gordura, liquidos,
liquido, gas, gases, oleo, oleos, madeira, papel.
Off-table refused, never snapped: other class
letters (classe e, classe f), bare `classe`,
digits, spelled-out numbers, stray digit/
number-word tokens.
Mandatory context outside span: token `extintor`,
`incendio`, `fogo` or `combate` (closed 4-token
list; bare `classe b`, bare `inflamaveis` and
`recarga classe b` without a context token
refused).
Exactly one span; two spans or mixed
letter+material forms refused.
Guard senses refused: preco, desconto, comprar,
venda, loja, promocao, aluguel, carro, moto, casa
(commerce/vehicle/home senses where a class or
material word is not extinguisher naming).
Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`fire_extinguisher_class_equivalence`+
`transformed_query`, only when AND empty; non-empty
AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (letter-form only /
material-form only), 3 phrasings/row/direction,
n=15/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
