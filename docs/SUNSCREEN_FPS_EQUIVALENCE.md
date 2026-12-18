# Sunscreen FPS equivalence (opt-in/shadow, night77)

PT-BR sunscreen FPS code naming <-> spelled naming,
e.g. `protetor solar fps 30` <-> `protetor solar fator
trinta`, both directions. Closed declared table, 6
rows: fps 15/fator quinze, fps 30/fator trinta,
fps 50/fator cinquenta, fps 60/fator sessenta,
fps 70/fator setenta, fps 100/fator cem. Naming
shorthand only: no efficacy, health, regulatory or
product claim. Off-table refused, never snapped:
fps 8/20/40/90 or any other digit token, spelled
number outside `fator <word>`, mixed `fps trinta` /
`fator 30`, bare code/word without marker.

Mandatory sunscreen context outside span (closed
8-token list: protetor, solar, filtro, pele,
bronzeador, uv, uva, uvb). Exactly one span; two
spans, mixed code+spelled, or stray digit/number-word
refused. Guard senses refused: video, jogo, monitor,
tela, camera, quadros (fps = frames-per-second sense),
temperatura, grau, graus, desconto, preco, comprar,
aniversario, idade (other senses).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `sunscreen_fps_equivalence`+`transformed_query`,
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
