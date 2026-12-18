# Screen-resolution equivalence (opt-in / shadow)

Status: local slice, NOT published, NOT wired into
`ContentIndex.search`. Default behaviour byte-identical.
Promotion to default is Lucas's gate (real consenting
corpus + his decision); spent holdouts
(NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Gap

The same display resolution is written three incompatible
ways in PT-BR commerce/support text: label (`1080p`),
marketing name (`full hd`, `4k`) and pixel dimensions
(`1920x1080`, `1920 por 1080`). No token is shared between
`monitor 1080p` and a document saying `monitor 1920x1080`,
so the AND set empties and relaxed partial match cannot
identify the target among repeaters sharing the context
word. No queued/merged slice covers this: numeric
equivalence never maps a label/name to a dimension pair,
identifier join/split does not know the resolution table,
and no `1080p`/`full hd` module exists in the repo or the
local night queue (nights 1-19 checked).

## Mechanism (wrapper only, zero tracked files modified)

`aurix/screen_resolution_equivalence.py` parses one
resolution per query, only with an explicit context token
(`tela`, `monitor`, `tv`, `televisao`, `resolucao`,
`video`, `display`, `painel`, `notebook`, `celular`,
`projetor`, `camera` -- accent-folded). Exact table only:

| label | dimensions | names |
|---|---|---|
| 144p | 256x144 | -- |
| 240p | 426x240 | -- |
| 360p | 640x360 | -- |
| 720p | 1280x720 | hd |
| 1080p | 1920x1080 | full hd, fullhd, fhd |
| 1440p | 2560x1440 | qhd, quad hd |
| 2160p | 3840x2160 | uhd, ultra hd, 4k |
| 4320p | 7680x4320 | 8k |

Presentations parsed: dimensions (`1920x1080`,
`1920 x 1080`, `1920×1080`, `1920 por 1080`), label
(`1080p`), name (above). Generated token forms: the
joined dimension token (`1920x1080`), the split pair
(`1920 1080`, which also matches spaced/`por` documents),
the label and every name. Rescue is additive only when
the working AND query is empty, capped at
`floor(limit*3/10)` fresh hits interleaved after baseline
hits, each annotated `screen_resolution_equivalence=True`
plus `transformed_query`; baseline hits annotated False.

## Guards (anti-ambiguity)

- No context token -> refuse (bare `4k` is a price or a
  run, bare `hd` is a hard drive: untouched).
- Ambiguous marketing labels refused, never guessed:
  `2k` (DCI 2048x1080 vs 2560x1440), `wqhd` (3440x1440
  ultrawide vs QHD), `sd`/`vga`/`480p` (640x480 vs
  854x480), `540p`, `900p` and any label/dimension pair
  outside the exact table (e.g. `1920x1200` WUXGA,
  `4096x2160` DCI 4K).
- Portrait swap refused (`1080x1920` is a different
  presentation, not silently equated).
- Interlaced refused (`1080i` is not `1080p`); glued
  refresh rates refused (`1080p60`, `4k60`).
- Refuse zero, leading-zero codes, negatives, decimals,
  chained dimensions (`1920x1080x60`), more than one
  resolution per query (even a consistent pair such as
  `monitor 4k 3840x2160`), and any leftover
  number-separator-number pattern after collapsing.

## Limitations (declared)

- Table is the 16:9 consumer ladder only: ultrawide,
  16:10, 4:3 and DCI resolutions get no rescue -- exactness
  over coverage.
- A query naming a resolution with no context word
  (`full hd` alone) is refused by design.
- Synthetic fixture only: mechanism evidence, not
  real-corpus quality.

## Pre-registered synthetic gate (frozen before execution)

Fixture `aurix/evaluation/screen_resolution_equivalence.py`:
300 fillers; 30 repeaters per context (12 contexts)
sharing the context word title-boosted but no resolution
token, so partial match cannot identify targets; 20
targets per arm (5 named resolutions x 4 contexts, arm
contexts disjoint). Arms: `label_query` (doc dimensions),
`dims_query` (doc marketing name), `name_query` (doc
label). Controls: `correct` (query already in document
form), `nonsense` (valid resolution, no document),
`guard` (refused forms above).

PASS iff every arm Recall@10 delta >= +0.50, one-sided
sign-test p < 0.01, only-baseline == 0; correct /
nonsense / guard results identical to baseline (modulo
annotations, all False); rescue p95 < 80 ms.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_screen_resolution_equivalence.py`
