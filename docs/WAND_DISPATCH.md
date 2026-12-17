# Skew-measured WAND/OR dispatch (opt-in shadow, 2026-12-17)

#181 paired exact WAND (#179) against full OR accumulation on
the same capped postings: identical top-k 48/48, but WAND
0.24× (slower) with 4.6% pruning on a Zipf corpus without
#179's score skew. Neither path dominates, so this slice adds
the per-query dispatcher a wiring would need —
`aurix/evaluation/wand_dispatch.py`, shadow only: nothing is
wired into `search`, the default is byte-identical, no
promotion, and no spent holdout (NFCorpus/FiQA/ArguAna/SQuAD)
is touched. Both paths return the identical exact top-k, so a
wrong choice costs latency, never correctness.

## Decision (measured from the postings, bounded probe)

Amortised per-term state is built once (ordered postings with
canonical `(source, id)` rank as WAND `seq` per #180/#181,
maximum, top-head keys, stride-sampled seq positions) — the
structure a wiring would maintain incrementally. Per query,
over the majority-capped terms exactly as `_relaxed_fallback`
(duplicates grouped by weight, `exclude` honoured):

- **`theta_lb`** — proven lower bound on the k-th best score:
  top-head keys (≤20/term at limit 10) scored exactly by dict
  lookup; the limit-th best probed score cannot exceed the
  true k-th best. Only term subsets whose summed maxima reach
  `theta_lb` can qualify a document for evaluation; their
  expected size under term independence estimates evaluated
  documents. When one maximum alone reaches `theta_lb` (the
  #181 regime: median theta 11 vs median maximum ~13) every
  union document qualifies and OR wins by construction.
- **`ramp_fraction`** — seq position of the limit-th probed
  document scoring ≥ `theta_lb`. Until theta is established
  WAND evaluates nearly everything: #179's extreme scores
  with the 10 shared documents spread through seq order
  evaluate 28,501/30,010 documents. Predicted evaluated is
  `union_est·ramp + qualifying_est·(1−ramp)`.
- **`predicted_iterations`** — pointer-skip steps, estimated
  by simulating the pivot logic on stride-sampled seq
  positions (≤256/term), scaled to full entries, and only
  when evaluated cost alone does not already decide OR.
  This is decisive in Python: #179's extreme scores/lengths
  with singles **interleaved** in seq order evaluate only 10
  documents yet take ~10k skip iterations (62 ms vs OR
  19.6 ms locally); **clustered** by term (the #179 seq
  arrangement) the same skip jumps whole clusters and wins.

WAND is chosen only on a predicted win with margin:
`(predicted_evaluated·4.5 + predicted_iterations·8) ≤
0.5·entries`, where 4.5 is #181's measured per-unit ratio
(~2.14 µs/evaluated doc vs ~0.48 µs/scanned entry) and 8 the
interleaved-extreme skip ratio (~6.2 µs vs ~0.65 µs). Small
unions (<1024 entries), single-term and >10 distinct capped
terms always take OR.

## Measured (deterministic synthetic, local, limit 10)

| regime | choice | top-k identical | dispatch eval / full eval | dispatch vs always-OR |
|---|---|---|---|---|
| extreme clustered (#179 arrangement, 30,010 docs) | WAND 1/1 | 1/1 | 10 / 30,010 (30,000 entries pruned) | **83×** (0.20 ms vs 16.7 ms) |
| extreme interleaved (same scores/lengths) | OR 1/1 | 1/1 | 30,010 / 30,010 (WAND would eval 10, ~15k pred. iterations) | 0.97× (avoids WAND's ~0.3×) |
| many-head clustered (200 shared, 10,202 docs) | WAND 1/1 | 1/1 | 200 / 10,202 | **6.3×** (0.67 ms vs 4.2 ms) |
| many-head interleaved (200 shared spread) | OR 1/1 | 1/1 | 10,200 / 10,200 (WAND would eval 650, slower) | 0.85× |
| flat uniform, no skew (6,000 docs, 48 queries) | OR 48/48 | 48/48 | 74,375 / 74,375 | 0.87× median (decision overhead) |
| Zipf #181 corpus (6,000 docs, 48 queries) | OR 48/48 | 48/48 | 102,905 / 102,905 | 0.92× median (avoids always-WAND 0.24×) |

State build is separate/amortised (237–372 ms for these
corpora, dominated by rebuilding postings from `entries()`;
a wiring maintains it incrementally). Latencies are
single-machine indicative; choices, identity and
evaluated/pruned counts are deterministic. Decision overhead
on the OR path is the honest cost of dispatch (~8–13% here);
it buys never taking the 0.24× always-WAND path and taking
WAND only where measured skew + ramp + clustering predict a
win with 2× margin.

## Limits

`current` ranking only (idf/bm25 need per-document
contributions supplied to WAND, per #179). `exclude` is
honoured in the probe and both paths but not in the union
estimate. Cost constants are single-machine calibrations;
independence/ramp/sample estimates are absorbed by the 0.5
margin, not exact. Wiring/promotion still needs the
pre-registered untouched-corpus gate (licensed/consented
corpus, docs from #176) and Lucas's decision; a wiring must
also maintain ordered postings/head/samples incrementally in
register/replace/remove.
