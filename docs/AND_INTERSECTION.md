# Exact AND intersection (opt-in shadow, 2026-12-17)

Bottleneck: `ContentIndex._ranked` builds the AND candidate
set as `set(min(postings, key=len))` then `keys &= set(p)` for
every posting — a materialised set per query term, including
the largest posting and the smallest twice. Work and
transient memory are O(sum of document frequencies), not
O(smallest df). #177 bounded top-k selection, #178/#179/#181
attacked the OR fallback (budget/WAND, exact but
skew-conditional); the AND intersection was unmeasured.

`aurix/and_intersection.py::intersect_postings` is the opt-in
alternative, **not wired into `search`** — default
byte-identical, no promotion. Strategies: `"set"` replicates
today's code as the paired arm; `"probe"` iterates the
smallest posting and membership-tests the others (ascending
df, short-circuit), at most `min_df * (unique_terms - 1)`
lookups and zero materialisation; `"adaptive"` probes only
when `sum_df >= 6 * min_df * (unique_terms - 1)`, else keeps
the C set arm so flat shapes cannot regress into a Python
loop (the #181 lesson). Duplicate postings (same object,
i.e. duplicate query terms) are identity-deduped for the
candidate set only — duplicate-term scoring in `search` is
untouched — and an empty posting short-circuits with zero
work in every arm. `exclude` is removed exactly as `_ranked`
does. The selector is a pure function of the dfs, so the
choice is deterministic and pinned without timing.

## Measured (deterministic synthetic, local, median of 15)

Tuple `(source, id)` keys as in `ContentIndex`; latencies
single-machine indicative, work counters deterministic:

| shape (df) | set arm | probe | adaptive |
|---|---|---|---|
| 100 + 30,000 + 30,000 | 2.426 ms, 60,200 materialised | 0.029 ms, 200 lookups | probe, 0.030 ms |
| 10 + 30,000 + 30,000 | 2.220 ms, 60,020 materialised | 0.005 ms, 20 lookups | probe |
| 5,000 + 30,000 + 30,000 | 4.917 ms, 70,000 materialised | 2.349 ms, 10,000 lookups | probe, 2.259 ms |
| flat 30,000 x3 | 18.561 ms, 120,000 materialised | 12.207 ms, 60,000 lookups | set (no regression bet) |
| flat 5,000 + 5,000 | 1.781 ms | 1.658 ms | set |
| duplicate term, same 30,000 posting | — | 0 lookups (identity dedupe) | probe path |
| empty vs 30,000 | — | 0 work | 0 work |

Skew speedup 84x at df 100+30k+30k; the crossover probe/set
was ratio ~3.5 parity, 6.5 probe 1.66x, flat ratio <=2 probe
slower on small-key shapes — hence the conservative ratio-6
switch rather than unconditional probing. Tests pin exact
equivalence of all three arms (300 randomised shapes incl.
duplicates/exclude), bounded probe work, the flat-shape set
choice, short-circuit lookup counts, and cross-check the
candidate set against `search(candidates="and")` itself
(duplicate term, empty AND and exclude included), so
replication drift fails loudly.

## Limits

Candidate set only: scoring, ranking, relaxed fallback and
dedupe are untouched, and nothing is wired into `search`.
Unlike the OR slices this needs no quality gate (the result
is exact by construction and pinned), but wiring is still a
default-path change: it needs Lucas's decision, and the
ratio-6 threshold is one machine's measurement — re-measure
before treating it as tuned. No spent holdout
(NFCorpus/FiQA/ArguAna/SQuAD) was touched, no corpus real,
no promotion.
