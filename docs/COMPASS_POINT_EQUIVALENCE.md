# Compass-point equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR weather, nautical and orientation texts name
a compass point two ways: the word (`vento nordeste`,
`rumo norte`, `direcao leste`) and the PT abbreviation
(`vento NE`, `rumo N`, `direcao L` — note PT `L` for
leste, not English `E`). Word and abbreviation share no
token, so the AND set empties against a text written
the other way.

Declared closed table (never extended or snapped):
`norte`/`n`, `nordeste`/`ne`, `leste`/`l`, `sul`/`s`.
Deliberately NOT in the table: `sudeste`/`se`,
`sudoeste`/`so`, `oeste`/`o`, `noroeste`/`no` — the
abbreviations `se`, `so` (só), `o` and `no` collide
with PT function words, so those four points are
refused outright rather than guessed. Also refused:
16-point forms (`nornordeste`, `nne`, ...), English
forms (`w`, `sw`, `nw`, `north`, ...), bare points.

Guards (context mandatory, anti-ambiguity):
- A direction context token is mandatory in the query:
  `vento`, `ventos`, `direcao`, `rumo`, `bussola`,
  `coordenada`, `coordenadas`, `orientacao`,
  `quadrante`, `navegacao`, `cardeal`, `colateral`.
  Bare `norte` / `ne` untouched (region/metaphor
  senses: `regiao norte`, `perder o norte`).
- Refused outright: off-table point words/abbreviations
  (`sudeste`, `sudoeste`, `oeste`, `noroeste`, `se`,
  `so`, `o`, `no`, 16-point and English forms) and
  region senses (`regiao`, `zona`, `america`,
  `hemisferio`, `polo`).
- Exactly one point per query; any leftover digit term
  outside the matched span refuses the query (azimuth
  degrees / wind speed are not this equivalence).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `compass_point_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): word_query (word + context against
abbreviation texts, n=8) and abbrev_query
(abbreviation + context against word texts, n=8),
correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0; correct/nonsense/
guard identical to baseline; rescue p95 < 80 ms.
Synthetic only (mechanism, not real-corpus quality);
no holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion = Lucas gate (real consenting
corpus + his decision).
