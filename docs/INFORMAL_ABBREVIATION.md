# PT-BR informal abbreviation (internetês) rescue — opt-in/shadow

Status: LOCAL SLICE ONLY, not published. Base: LU9DI/AURIX main
`8dc1ad9` (#187). Default behaviour byte-identical: nothing here is
wired into `ContentIndex.search`; the module runs only when a caller
explicitly asks. No real corpus, no promotion, no holdout spent.
Promotion needs a real consenting corpus and Lucas's decision.

## Gap

PT-BR informal writing abbreviates common words (`vc`, `tbm`, `hj`,
`qdo`, `msg`, `pfv`). A query in one register against a document in
the other empties the AND set; the relaxed fallback ranks by the
context term alone and the exact document can fall out of the top-k.
No existing opt-in covers this: acronym expansion (#187) learns only
corpus-declared parenthetical definitions, typo rescue is edit
distance (`vc`→`voce` is not a typo), PT morphology (#184) is
inflection, numeric equivalence (#185) is values. Queued local
slices (date, identifier, query cap/guard, AZTI fault, unit
conversion, roman numeral, compound join/split, ordinal) do not
cover informal abbreviations — deduped 2026-12-18.

## Design

1. A query whose AND set is non-empty is returned untouched.
2. Only a closed, declared table of unambiguous abbreviations
   transforms, in both directions (abbrev ↔ full form), including
   two multiword full forms (`pfv` ↔ `por favor`, `dnv` ↔ `de novo`).
3. Ambiguous forms are refused, never guessed: `pq` (porque/por
   que), `mt` (muito/Mato Grosso), `obg` (obrigado/obrigada),
   `num` (contraction em+um), `q`, `n`, `s`, `td`, `abs`.
4. Transformed query must produce a non-empty AND set with every
   token in vocabulary. Empty baseline: hits are the rescue.
   Non-empty relaxed baseline: additive only, at most
   `floor(limit*3/10)` slots intercalated B,B,R; baseline keeps
   majority and order. Rescued hits annotated
   `informal_abbreviation=True` + `transformed_query`.
5. Bounded: ≤20 distinct query terms, ≤3 abbreviation units,
   ≤16 transformed queries.

Known limitation: the table is declared, not learned; register
mismatch outside the table is not rescued. Synthetic evidence
measures the mechanism only.

## Pre-registered synthetic gate (frozen BEFORE first execution)

Fixture: `aurix/evaluation/informal_abbreviation.py`, new synthetic
data only; spent NFCorpus/FiQA/ArguAna/SQuAD untouched. 30 exact-
context repeaters per context bury the target under relaxed baseline.

- abbrev (20): doc full form, query abbreviation.
- reverse (20): doc abbreviation, query full form.
- multiword (10): `pfv`/`dnv` ↔ `por favor`/`de novo`, both ways.
- correct (20): verbatim query — must be identical to baseline.
- nonsense (20): abbreviation + mismatched context — identical,
  zero rescued.
- guard (10): ambiguous forms (`pq`, `mt`, `obg`, `num`, `q`) —
  identical, never transformed.

Gate: abbrev/reverse/multiword target Recall@10 delta ≥ +0.50 vs
relaxed baseline, one-sided paired sign test p < 0.01 per arm, no
baseline-only case, correct/nonsense/guard fully identical,
rescue p95 < 80 ms/query. A failed gate is reported as failed;
thresholds are not moved after seeing results.
