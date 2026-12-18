# Chess piece equivalence (opt-in/shadow, night68)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
are never reused; this gate is synthetic only.

## Equivalence (PT-BR <-> EN)

Chess pieces are named in Portuguese in Brazilian chess
material and in English in imported books, engine output
and piece-set listings. This slice maps one naming to
the other, both directions:

- `xadrez rei` <-> `xadrez king`
- `xadrez rainha` <-> `xadrez queen`
- `xadrez torre` <-> `xadrez rook`
- `xadrez bispo` <-> `xadrez bishop`
- `xadrez cavalo` <-> `xadrez knight`
- `xadrez peao` <-> `xadrez pawn`

## Closed declared table (no snap)

Only these 6 pairs exist: rei/king, rainha/queen,
torre/rook, bispo/bishop, cavalo/knight, peao/pawn.
Declared variants accepted, all mapping to the canonical
singular of the other side: PT dama (queen, common
Brazilian chess usage) and plurals reis/rainhas/torres/
bispos/cavalos/peoes; EN plurals kings/queens/rooks/
bishops/knights/pawns. Output is always the canonical
singular form. Off-table names are refused, never
snapped: `castle` (rook nickname, also the castling
verb), `elefante`/`camelo` (fairy/other-game pieces),
`damas`/`checkers`/`draughts` (another game), shogi and
xiangqi naming.

## Mandatory context and refusals

A chess context token outside the piece span is
mandatory (closed list, 16 tokens): xadrez, chess,
tabuleiro, board, peca, pecas, piece, pieces, xeque,
check, xequemate, checkmate, gambito, gambit, roque,
castling. Bare `rei` / `king` is refused. Exactly one
piece span is required: two pieces, or a PT and an EN
piece together, refuse. Any digit refuses (algebraic
square notation such as e4 not modelled).

Guard senses refused: carnaval/coroa (rei as carnival
king/crown), abelha (rainha as bee), predio/edificio
(torre as building), igreja/catolico/papa (bispo as
clergy), animal/fazenda/hipismo (cavalo as horse),
obra/construcao/pedreiro (peao as labourer),
castle/elefante/camelo/damas/checkers/draughts/shogi/
xiangqi (off-table or other-game naming). Accents and
case are folded (`peão` = `peao`, `peça` = `peca`).

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `chess_piece_equivalence` and
`transformed_query`. Non-empty AND results are returned
exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only
PT-form documents, one only EN-form documents, one
document per table pair plus distractors; queries in
the opposite naming (3 phrasings per pair per direction,
n=18 per direction). A tiny standalone AND index stands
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

6 declared standard pieces only; fairy pieces and
other chess variants under-fire by design (guarded
out). Plural variants are accepted but output is
canonical singular, so a plural-form corpus is not
matched by the rescue query. Algebraic notation with
digits refuses. `dama` maps to queen only under chess
context; a PT corpus using `dama` as its canonical form
is not matched by the EN->PT rescue (which emits
`rainha`). Synthetic fixture proves mechanism, not
retrieval quality on real data.
