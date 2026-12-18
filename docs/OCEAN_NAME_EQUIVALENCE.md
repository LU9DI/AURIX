# Ocean name equivalence (opt-in/shadow, night72)

PT-BR <-> EN ocean naming, e.g. `oceano atlantico` <->
`oceano atlantic`, both directions, single token. Closed
declared table, 5 pairs: atlantico/atlantic,
pacifico/pacific, indico/indian, artico/arctic,
antartico/antarctic. Naming only: no geographic-boundary,
depth or current claim. Off-table variants refused, never
snapped: austral/meridional/southern (alternative name for
the Antarctic/Southern Ocean), antartida/antarctica
(continent, not the ocean), indiano (person/language).

Mandatory ocean context outside span (closed 16-token list:
oceano, ocean, mar, sea, aguas, waters, costa, coast,
litoral, corrente, current, navegacao, navigation,
profundidade, depth).
Exactly one ocean token; two oceans / PT+EN together /
any digit refused. Guard senses refused: indiano, india,
hindu, lingua, cultura, nativo, tribo (indian people/
language), calmo, tranquilo, pacifista, protesto
(pacifico = peaceful), hotel, empresa, companhia, aerea,
marca (brand/company senses), austral, meridional,
southern, antartida, antarctica, continente, continent,
atlantida, atlantis (myth).

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `ocean_name_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (PT-form only / EN-form only),
3 phrasings/pair/direction, n=15/direction. PASS iff:
Recall@10 rescue >=0.95 and > baseline both directions,
only-baseline=0, correct/nonsense/guard controls identical,
rescue p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never reused.
Synthetic fixture proves mechanism, not real corpus;
promotion/default + real consenting corpus = Lucas gates.
