# Planet name equivalence (opt-in/shadow, night71)

PT-BR <-> EN planet naming, e.g. `planeta marte` <->
`planeta mars`, both directions, single token. Closed
declared table, 6 pairs whose folded token differs:
mercurio/mercury, terra/earth, marte/mars,
saturno/saturn, urano/uranus, netuno/neptune.
Naming only: no orbital, physical or astrological claim.
venus/jupiter fold identically in both languages and are
deliberately excluded and refused; plutao/pluto (dwarf
planet, off-table) refused, never snapped. Declared PT
variant `terras`? No: plural refused (not declared).

Mandatory astronomy context outside span (closed list:
planeta, planetas, planet, planets, astronomia,
astronomy, orbita, orbit, telescopio, telescope,
sistema, solar, espacial, space, nasa, sonda, probe).
Exactly one planet token; two planets / PT+EN together /
any digit refused. Guard senses refused: termometro/
elemento/quimico/toxico (mercurio element), solo/terreno/
agricultura/plantio (terra soil), carro/modelo/automovel
(saturno car), uranio/radioativo (urano/uranium confusion),
deus/mitologia (mythology), horoscopo/astrologia/signo
(astrology, night70 domain), venus, jupiter, plutao, pluto.

Wrapper only, zero tracked files modified, default
byte-identical. Rescue additive capped floor(limit*3/10),
annotated `planet_name_equivalence`+`transformed_query`,
only when AND empty; non-empty AND returned as-is.

## Pre-registered synthetic gate (before first execution)
Two synthetic corpora (PT-form only / EN-form only),
3 phrasings/pair/direction, n=18/direction. PASS iff:
Recall@10 rescue >=0.95 and > baseline both directions,
only-baseline=0, correct/nonsense/guard controls identical,
rescue p95 <5ms. Sign test reported. Holdouts spent
(NFCorpus, FiQA, ArguAna, SQuAD shadow) never reused.
Synthetic fixture proves mechanism, not real corpus;
promotion/default + real consenting corpus = Lucas gates.
