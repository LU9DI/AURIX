# Crochet hook size equivalence (opt-in/shadow, night82)

PT-BR crochet hook size code naming <-> spelled
naming, e.g. `agulha croche 4mm` <-> `agulha croche
quatro mm`, `croche 6mm` <-> `croche seis mm`, both
directions. Closed declared table, 7 rows: 2mm/dois mm,
3mm/tres mm, 4mm/quatro mm, 5mm/cinco mm, 6mm/seis mm,
7mm/sete mm, 8mm/oito mm. Naming shorthand only:
declared rows only, no claim about yarn fit, gauge,
material, ergonomics or any product. Off-table refused,
never snapped: 1mm/9mm/10mm or any other digit token
(incl. decimal sizes like 3.5mm / tres virgula cinco mm
and split `4 mm`), mixed `quatro mm` variants outside
table, stray number-word (um..quinze), bare `mm` or
`virgula`.

Mandatory crochet context outside span (closed 3-token
list: agulha, agulhas, croche). Exactly one span; two
spans, mixed code+spelled, or stray digit/number-word
refused. Guard senses refused: seringa, injecao,
vacina, tatuagem, piercing, costura, preco, desconto,
telefone, celular (medical/tattoo/sewing/commerce/phone
senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `crochet_hook_size_equivalence`+
`transformed_query`, only when AND empty; non-empty AND
returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (code-form only / spelled-form
only), 3 phrasings/row/direction, n=21/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline both
directions, only-baseline=0, correct/nonsense/guard
controls identical, rescue p95 <5ms. Sign test
reported. Holdouts spent (NFCorpus, FiQA, ArguAna,
SQuAD shadow) never reused. Synthetic fixture proves
mechanism, not real corpus; promotion/default + real
consenting corpus = Lucas gates.
