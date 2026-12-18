# Network cable category equivalence (opt-in/shadow, night89)

PT-BR network-cable naming: category form
`cabo de rede cat6` <-> nominal bandwidth form
`cabo de rede 250 mhz`, both directions.
Closed declared table, 5 rows (declared rows only,
no derivation of other categories/frequencies):
cat5e = 100 mhz,
cat6 = 250 mhz,
cat6a = 500 mhz,
cat7 = 600 mhz,
cat8 = 2000 mhz.
Input aliases: `cat 6` / `categoria 6` (and 5e/6a/7/8)
accepted, output canonical `cat6`; frequency unit
mhz only (`250mhz` accepted, output `250 mhz`).
Naming shorthand only: no claim about achieved
speed, length, shielding, installation, compliance
or any product. Cat5 (also 100 mhz nominally) is
deliberately excluded so the reverse map stays
unambiguous; it is refused, never snapped to cat5e.
Off-table refused, never snapped: other categories
(cat5, cat6b, cat7a, cat8.1, cat9), other frequencies
(125, 300 mhz), ghz forms (1 ghz, 2 ghz — no unit
conversion), bare numbers, stray digit/number-word
tokens.

Mandatory cable context outside span (closed
4-token list: cabo, cabos, ethernet, cabeamento).
Exactly one span; two spans or mixed
category+frequency forms refused.
Guard senses refused: preco, desconto, wifi,
roteador, internet, velocidade, download, upload,
mbps, gbps, fibra, coaxial, hdmi, usb, antena,
celular, telefone, radio, fm, processador, memoria
(commerce/wireless/broadband/other-cable/radio/
computer senses where a category or mhz figure is
not twisted-pair cable naming).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped
floor(limit*3/10), annotated
`network_cable_category_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (category-form only /
frequency-form only), 3 phrasings/row/direction,
n=15/direction.
PASS iff: Recall@10 rescue >=0.95 and > baseline
both directions, only-baseline=0,
correct/nonsense/guard controls identical, rescue
p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never
reused. Synthetic fixture proves mechanism, not
real corpus; promotion/default + real consenting
corpus = Lucas gates.
