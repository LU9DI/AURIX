# Battery-size equivalence (opt-in/shadow) — night23 local slice

Status: LOCAL ONLY, not published, not wired into
`ContentIndex.search`. Default byte-identical: nothing here
runs unless a caller explicitly invokes
`search_battery_equivalence`. Promotion to default and
any real-corpus claim are Lucas gates (real consenting
corpus + his decision). Spent holdouts
(NFCorpus/FiQA/ArguAna/SQuAD) are not reused.

## Gap

`pilha palito` and `pilha AAA` / `pilha LR03` name the
same cell with no shared size token, so an AND query
empties against a document written the other way. PT-BR
colloquial names (palito/pequena/média/grande), ANSI
labels (AAA/AA/C/D/9V), IEC codes (LR03/LR6/LR14/LR20/
6LR61) and common coin-cell aliases (CR2032/DL2032,
LR44/AG13/A76) are three-plus naming systems for one
closed set of sizes. No prior local slice (nights 1-22)
or merged opt-in covers battery sizes: identifier
equivalence handles generic codes, unit conversion
converts quantities, and neither knows this table.
Dedupe: grep of `aurix-night*/MANIFEST*.md` found no
pilha/bateria slice (only English "search battery" test
harness names in old clones).

## Design

Wrapper only (`aurix/battery_equivalence.py`), mirroring
the established opt-in pattern: baseline search untouched;
rescue is additive, capped at `floor(limit*3/10)` when a
relaxed baseline exists (full `limit` only when baseline is
empty), annotated `battery_equivalence=True` +
`transformed_query`, and fires **only when the AND set is
empty**. One battery size per query.

Closed exact table (7 sizes, rewrite forms per size,
original excluded):

- AAA: `aaa`, `palito`, `lr03`, `r03`
- AA: `aa`, `pequena`, `lr6`, `r6`
- C: `c`, `media` (média), `lr14`, `r14`
- D: `d`, `grande`, `lr20`, `r20`
- 9V: `9v`, `9 volts`, `6lr61`, `6f22`, `pp3`, `mn1604`
  (`9 volt` also parsed, never generated)
- CR2032: `cr2032`, `dl2032`, `ecr2032`
- LR44: `lr44`, `ag13`, `a76`, `sr44`

R-codes are the zinc-carbon IEC designations of the same
physical size as the LR alkaline codes; SR44 is the
silver-oxide cell of LR44 dimensions. Chemistry is not
distinguished, only size.

## Anti-ambiguity guards (refuse, never guess)

- Explicit context token mandatory (`pilha`, `pilhas`,
  `bateria`, `baterias`): bare `palito` is a toothpick or
  matchstick, bare `pequena`/`media`/`grande` are generic
  adjectives, bare `aa`/`c`/`d` are not sizes at all.
- Non-cell context refused even with a context token
  (`carro`, `automotiva`, `automotivo`, `veiculo`,
  `caminhao`, `moto`, `celular`, `notebook`, `solar`,
  `estacionaria`, `tracionaria`, `dente`, `fosforo`,
  `churrasco`, `espeto`): a car/phone/stationary battery
  described as `grande`/`media` is not a D/C cell.
- Exactly one size unit: two labels refused even when
  they agree (`pilha aa lr6`, `pilha palito aaa`).
  Spaced label `a a` refused.
- Off-table sizes refused, never snapped: `aaaa`,
  `cr2025`, `lr41`, `lr06` (non-IEC spelling of LR6),
  bare voltage `1,5v`, bare `9`.
- Any leftover digit token refused (`pilha aa 4`):
  quantities/pack counts are out of scope.
- At most 20 unique terms; limit 1..100; ranking
  `current|idf|bm25`; candidates `and|relaxed`.

## Honest limitations

- Chemistry/voltage not distinguished: `r6` (zinc) and
  `lr6` (alkaline) equate by size; a query that cares
  about chemistry gets annotated shadow rescue only, on
  an empty AND. Rechargeable NiMH AA (HR6) is out of
  scope and refused.
- Only 7 sizes: AAAA, A23, other coin cells
  (CR2025/CR2016/LR41/...), bare numeric coin shorthand
  (`2032`, `357`) and brand-only codes beyond DL/ECR/
  MN1604/PP3 are out of scope.
- `bateria grande`/`bateria media` with no guard word
  are read as D/C cells; that is the PT-BR retail usage,
  but a generic "big battery" query would also match —
  annotated, empty-AND only.
- Synthetic fixture only: mechanism evidence, not
  real-corpus quality. The staging evaluation uses a tiny
  standalone AND index (pytest and the repo clone are not
  used in this staging); on publication the wrapper must
  be re-checked against the live `ContentIndex` API
  (`search`/`vocabulary_report`, as in prior slices).

## Pre-registered synthetic gate (frozen before execution)

Written before the first run of the evaluation; the
manifest records this file's sha256.

- Fixture: deterministic synthetic documents (fillers +
  context repeaters sharing only the context word, so
  partial match cannot identify targets). Only 7 sizes
  exist in the table, so each arm gets its own index
  (reusing sizes across arms in one index would
  cross-contaminate: a same-size document in the other
  form would satisfy AND and correctly suppress rescue).
  Arms, n=7 each (one case per table size):
  - `colloquial_query`: query in PT-BR colloquial/ANSI
    form (`pilha palito`, `pilha pequena`, `pilha media`,
    `pilha grande`, `pilha 9 volts`, `pilha cr2032`,
    `pilha lr44`), document in IEC/alias form
    (`lr03`, `lr6`, `lr14`, `lr20`, `6lr61`, `ecr2032`,
    `a76`).
  - `code_query`: query `bateria <IEC/alias>`, document
    `bateria <colloquial/alias>` (reverse direction;
    9V document is `9 volts`, CR2032 document `dl2032`,
    LR44 document `ag13`).
  - `ansi_query`: query `pilha <ANSI/alias>` (`aaa`,
    `aa`, `c`, `d`, `9v`, `dl2032`, `ag13`), document
    `pilha <colloquial/other alias>` (`palito`,
    `pequena`, `media`, `grande`, `mn1604`, `cr2032`,
    `sr44`).
  - `correct`: query form = document form (control).
  - `nonsense`: valid sizes, no target (control).
  - `guard` (n=16): refused/ambiguous queries (control).
- Pass criteria, all required:
  - `colloquial_query`, `code_query` and `ansi_query`:
    Recall@10 delta (rescue - baseline) >= +0.50 each,
    one-sided sign-test p < 0.01 each (7/7 wins gives
    p = 1/128 = 0.0078), only-baseline hits = 0.
  - `correct`/`nonsense`/`guard`: results identical to
    baseline (ids and order) in every case.
  - Rescue-path p95 latency < 80 ms.
- No real corpus, no holdout, no promotion claim.
