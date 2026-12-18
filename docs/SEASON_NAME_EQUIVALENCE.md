# Season name equivalence (opt-in/shadow, night73)

PT-BR <-> EN season naming, e.g. `estacao primavera` <->
`estacao spring`, both directions, single token. Closed
declared table, 4 pairs: primavera/spring, verao/summer,
outono/autumn, inverno/winter. Naming only: no claim
about dates, hemisphere timing or climate. Off-table
variants refused, never snapped: fall (alternative EN
name for autumn, also = queda), estio (archaic PT summer).

Mandatory season context outside span (closed 16-token
list: estacao, estacoes, season, seasons, clima, climate,
solsticio, solstice, equinocio, equinox, hemisferio,
hemisphere, calendario, calendar, ano, year).
Exactly one season token; two seasons / PT+EN together /
any digit refused. Guard senses refused: fall, queda
(fall = drop), mola, fonte, nascente (spring = coil/
source), temporada, episodio, episode, serie (TV season),
colecao, moda, loja (fashion collection), hotel, empresa,
marca (brand/company senses), estio.

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `season_name_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (PT-form only / EN-form only),
3 phrasings/pair/direction, n=12/direction. PASS iff:
Recall@10 rescue >=0.95 and > baseline both directions,
only-baseline=0, correct/nonsense/guard controls identical,
rescue p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never reused.
Synthetic fixture proves mechanism, not real corpus;
promotion/default + real consenting corpus = Lucas gates.
