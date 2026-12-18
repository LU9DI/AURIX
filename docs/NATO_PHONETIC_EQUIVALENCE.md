# NATO phonetic equivalence (opt-in/shadow, night93)

PT-BR spelling-alphabet naming: code-word form
`alfabeto fonetico alfa` <-> letter form
`alfabeto fonetico a`, both directions.
Closed declared table, 26 rows (declared rows only,
no derivation of other code words/letters):
alfa=a, bravo=b, charlie=c, delta=d, echo=e,
foxtrot=f, golf=g, hotel=h, india=i, juliett=j,
kilo=k, lima=l, mike=m, november=n, oscar=o,
papa=p, quebec=q, romeo=r, sierra=s, tango=t,
uniform=u, victor=v, whiskey=w, xray=x,
yankee=y, zulu=z.
Accents folded on input (india/quebec with accent
accepted), output canonical folded code word / bare
lowercase letter. Naming shorthand only: no claim
about any person, place, brand or organisation
sharing a code word (hotel, india, lima, papa,
oscar, delta, tango are ordinary words too).
Variants/synonyms deliberately excluded so the map
stays unambiguous and refused, never snapped:
alpha, juliet, whisky, eco, xis, uniforme,
split `x ray` (token `ray` refuses the query).
Off-table refused, never snapped: digits, spelled-out
numbers, stray digit/number-word tokens, code words
outside the 26 declared rows.
Mandatory context outside span: token `fonetico`
or `nato` (closed 2-token list; bare `alfa`, bare
`a` and `alfabeto alfa` without fonetico/nato
refused).
Exactly one span; two spans or mixed word+letter
forms refused.
Guard senses refused: preco, desconto, comprar,
venda, loja, reserva, passagem, viagem,
restaurante, filme, premio (commerce/travel/award
senses where a code word is an ordinary noun, not
spelling-alphabet naming).
Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`nato_phonetic_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (code-word-form only /
letter-form only), 3 phrasings/row/direction,
n=78/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
