# Musical-note equivalence — opt-in/shadow slice

## Gap

PT-BR music text names the same pitch three ways with no
shared token: solfejo (`nota la4`), scientific pitch
notation (`nota a4`), and frequency / MIDI number
(`nota 440 hz`, `nota midi 69`). The AND set empties
against a document written another way and the relaxed
fallback cannot identify the target among context-word
repeaters. No queued slice covers pitch names (paper-size
night22 owns bare `a4` as a sheet; here a music context
token is mandatory and paper context is refused).

## Slice

Closed exact table: natural notes only (do/re/mi/fa/sol/
la/si = c/d/e/f/g/a/b), octaves 3..5 (21 pitches), equal
temperament A4 = 440 Hz, frequency
`440 * 2**((midi-69)/12)` rounded to 2 decimal places,
PT-BR decimal comma, integral frequencies written bare
(`440 hz`, `196 hz`). Forms generated per pitch:
`{solfejo}{octave}`, `{letter}{octave}`, `{freq} hz`,
`{freq} hertz`, `midi {midi}`. Parse-only, never
generated: dot-decimal frequency (`261.63 hz`) and the
`,00` spelling of integral frequencies (`440,00 hz`).
Nothing is wired into `ContentIndex.search`; the wrapper
`search_musical_note_equivalence` is opt-in/shadow, the
working AND query is untouched, and rescue is additive,
annotated (`musical_note_equivalence` +
`transformed_query`), capped at floor(limit*3/10), and
fires only when the AND set is empty. Default behaviour
is byte-identical (zero tracked files modified).

## Guards (refuse, never snap/repair)

- Context token mandatory (`nota`/`notas`/`musical`/
  `musica`/`afinacao`/`diapasao`/`frequencia`): bare
  `la4`, `a4` and `440 hz` are untouched.
- Other-domain context refused: `papel`, `folha`,
  `impressora` (A4 sheet), `prova`, `escola`, `aluno`
  (school grade), `fiscal` (nota fiscal).
- Exactly one pitch unit per query; two units (even
  agreeing, `nota la4 a4`) refused.
- Accidentals refused, never enharmonically repaired:
  `nota do#4`, `nota c#4`, `nota sib3`, `nota do
  sustenido 4` (no accidental form exists in the table).
- Off-table values refused, never snapped: octaves
  outside 3..5 (`nota la2`, `nota a6`), non-A440 tuning
  (`nota 442 hz`, `nota 441 hz`), trailing-zero
  frequency (`nota 261,630 hz`), MIDI outside the table
  (`nota midi 60` is in table; `nota midi 61` chromatic
  and `nota midi 69,5` refused).
- Bare names/numbers refused: `nota la`, `nota a`,
  `nota 440` (no unit), glued `nota 440hz`/`nota midi69`.
- Leftover digit-bearing terms refused
  (`nota la4 corda 2`).

## Honest limitations

- Natural notes only: chromatic pitches (do sustenido,
  si bemol) have no form here; extending needs an
  enharmonic policy decision, not a snap.
- A440 equal temperament only: orchestras tuning to
  442 Hz and historical temperaments are refused, and
  frequency rounding to 2 dp means a document writing
  `261,6 hz` (1 dp) is not matched.
- Octave convention is scientific pitch notation
  (middle C = do4/c4/midi 60); Yamaha-style do3 for
  middle C is a different convention and not claimed.
- Frequency form can in principle match a document that
  mentions `nota` plus an unrelated `440 hz` (e.g. mains
  harmonics); rescue is empty-AND-only, capped, annotated.
- Synthetic fixture only: mechanism, not real-corpus
  quality. Promotion requires a real consenting corpus
  and Lucas's decision (his gate). Spent holdouts
  (NFCorpus/FiQA/ArguAna/SQuAD) untouched.

## Pre-registered synthetic gate (frozen before execution)

NEW deterministic synthetic fixture, per-arm index
(300 fillers + 30 context-word repeaters + 21 targets,
natural notes octaves 3..5), tiny standalone AND/relaxed
index standing in for `ContentIndex` in staging (same
`search`/`vocabulary_report` surface; re-check against
the live API on publication). Arms (n=21 each):

- `solfejo_query`: `nota {solfejo}{oct}` -> doc
  `nota {letter}{oct}`
- `letter_query`: `nota {letter}{oct}` -> doc
  `nota {freq} hz`
- `freq_query`: `nota {freq} hz` -> doc `nota midi {midi}`
- `correct`: query already matches its document
- `nonsense`: pitch query, no target in index
- `guard`: 16 guard queries, no target in index

PASS iff every rescue arm has Recall@10 delta >= +0.50,
one-sided sign p < 0.01 and only-baseline = 0;
correct/nonsense/guard result id lists are identical to
baseline for every case; and rescue p95 latency < 80 ms.
No threshold, fixture or arm may change after first
execution; a failure is reported as a failure.
