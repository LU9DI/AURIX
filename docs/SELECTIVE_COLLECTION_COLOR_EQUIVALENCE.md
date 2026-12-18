# Selective-collection colour equivalence (opt-in/shadow, night94)

PT-BR selective-collection (coleta seletiva) bin
naming: colour form `coleta seletiva azul` <->
material form `coleta seletiva papel`, both
directions.
Closed declared table, 10 rows (declared rows only,
no derivation of other colours/materials):
azul=papel, vermelho=plastico, verde=vidro,
amarelo=metal, marrom=organico, preto=madeira,
laranja=perigoso, branco=saude, roxo=radioativo,
cinza=geral.
Accents folded on input (plastico/organico/saude
with accent accepted), output canonical folded
colour / material token. Naming shorthand only:
the material token is a one-word shorthand for the
bin's waste class, not a claim about the full
official wording or about any specific item's
disposal route (geral/saude/perigoso are ordinary
words too; laranja is also a fruit).
Variants/synonyms deliberately excluded so the map
stays unambiguous and refused, never snapped:
papelao, organicos, perigosos, radioativos,
reciclavel, ambulatorial, contaminado, and the
gendered colour forms vermelha, amarela, branca,
roxa, preta.
Off-table refused, never snapped: other colours
(rosa, bege), other materials, digits, spelled-out
numbers, stray digit/number-word tokens.
Mandatory context outside span: token `coleta`,
`seletiva`, `lixeira` or `reciclagem` (closed
4-token list; bare `azul`, bare `papel` and
`descarte azul` without a context token refused).
Exactly one span; two spans or mixed
colour+material forms refused.
Guard senses refused: preco, desconto, comprar,
venda, loja, tinta, parede, vestido, carro,
camiseta (commerce/paint/clothing/vehicle senses
where a colour or material word is not bin naming).
Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`selective_collection_color_equivalence`+
`transformed_query`, only when AND empty; non-empty
AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (colour-form only /
material-form only), 3 phrasings/row/direction,
n=30/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
