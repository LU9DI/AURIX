# Exact OR top-k via WAND pruning (opt-in shadow, 2026-12-17)

Bottleneck: `ContentIndex._relaxed_fallback` accumulates scores
over the whole OR union before top-k selection (#177 bounded
only the selection). #178 bounded the scan with a candidate
budget, but under truncation its scores are lower bounds and
quality is unmeasured. This slice is the exact counterpart:
classic WAND document-at-a-time pruning, **not wired into
`search`** — default behaviour byte-identical, no promotion.

`aurix/exact_or_topk.py::build_ordered_postings` prepares
seq-ordered posting lists once (the amortised structure a
wiring would maintain incrementally, with each term's maximum
contribution). `exact_or_topk` then fully scores a document
only when the summed maxima of the terms that could still
reach it can meet the current k-th best score — ties included,
so score-desc/seq-asc order matches full accumulation exactly —
skips pointers past unreachable documents, and stops once even
the total upper bound cannot meet the threshold.

Measured (synthetic local, 3 terms: 10 docs matching all three
at 10 each, 30,000 docs matching one term at 1; union 30,010,
limit 10): evaluated 10 documents, pruned 30,000 of 30,030
posting entries, query 0.029 ms vs 18.2 ms full accumulation;
one-time build 17.5 ms, amortised over repeated queries (a
single cold query is not faster). Tests pin exact equivalence
vs full accumulation over 60 randomised cases (ties, excludes,
empty/limit-above-union), the pruning case above, and
validation (non-negative finite contributions, int seq/limit).

Limits: contributions must be non-negative — true for the
`current` ranking; idf/bm25 reuse needs per-document
contributions, not raw counts. Pruning strength depends on
score skew: flat scores prune little (correctness unaffected).
No spent holdout (NFCorpus/FiQA/ArguAna/SQuAD) was touched.
Wiring into `search` or any promotion needs the pre-registered
gate on an untouched licensed/consented corpus and Lucas's
decision; the ordered-postings structure would have to be
maintained by the index under register/replace/remove.
