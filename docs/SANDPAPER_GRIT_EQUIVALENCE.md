# Sandpaper grit equivalence (opt-in/shadow, night62)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
are never reused; this gate is synthetic only.

## Equivalence (PT-BR)

In Brazilian retail, FEPA-coated abrasive paper is sold
both as `lixa grão 120` / `lixa 120` and as `lixa P120`.
The `P` prefix is the FEPA designation for the same
nominal grit grade, so the two spellings denote the same
grade. This slice maps one spelling to the other, in
both directions, and nothing else:

- `lixa grão 120` / `lixa 120` -> `lixa p120`
- `lixa p120` / `lixa p 120` -> `lixa 120`

## Closed declared table (no arithmetic, no snap)

Only these 19 grades exist for this slice:
40, 60, 80, 100, 120, 150, 180, 220, 240, 320, 400,
600, 800, 1000, 1200, 1500, 2000, 2500, 3000.
Any other number (e.g. 121, 90, 500) is refused, never
snapped to the nearest grade. No conversion to or from
microns, mesh, ANSI/CAMI or JIS grades: those are
different standards whose numbers are not identical, so
queries naming them are refused, not converted.

## Mandatory context and refusals

A context token outside the grit span is mandatory
(closed list): lixa, lixas, lixamento, abrasivo,
abrasiva, abrasivos, abrasivas. Bare `120` or `p120`
without context is refused.

Refused (transform returns None, baseline untouched):
off-table grades; two grit forms/numbers in one query;
leftover digits (e.g. sheet dimensions `230x280`);
spelled-out grades; guard senses: ansi, cami, jis,
japonesa/japones, micra/micras/micron/microns, mesh,
peneira, unha/unhas/manicure (nail files), lapis,
grafite, dental/dente. Accents and case are folded.

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `sandpaper_grit_equivalence`
and `transformed_query`. Non-empty AND results are
returned exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only P-form
documents, one only bare-form documents, one document
per table grade plus distractors; queries in the
opposite spelling (2 phrasings per grade per direction,
n=38 per direction). A tiny standalone AND index stands
in for the real index (no clone; pytest absent in this
VM, declared, nothing installed; tests run via a manual
harness). This measures mechanism, not a real corpus.

PASS requires all of:
- Recall@10 with rescue >= 0.95 in each direction, and
  strictly above the AND-only baseline in each direction;
- only-baseline successes = 0 (rescue never loses a hit
  the baseline had, on the gated queries);
- controls identical baseline vs rescue: correct-form
  queries, nonsense queries, guard/refusal queries
  (100% identical result lists);
- rescue p95 latency < 5 ms on the fixture.

## Limitations

19 common retail grades only; FEPA grades outside the
table (e.g. P16, P24, P36, P50, P70) under-fire by
design. Dimension-
bearing catalog queries (`lixa 120 230x280`) are refused
(leftover digits). `lixa 120` is read as grit only with
the closed context list; a quantity sense ("120 lixas")
would also transform — shadow conservatism accepts this
only because rescue fires solely on empty AND and is
annotated/capped. Synthetic fixture proves mechanism,
not retrieval quality on real data.
