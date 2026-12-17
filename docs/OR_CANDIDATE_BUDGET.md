# OR candidate budget (opt-in shadow, 2026-12-17)

Bottleneck: `ContentIndex._relaxed_fallback` accumulates scores
over the whole OR union of present query terms before top-k
selection (#177 bounded only the selection). Several
just-under-majority terms union to most of the corpus, so the
scores dict and scan grow with union size, not with `limit`.

`aurix/or_candidate_budget.py::bounded_or_candidates` is the
opt-in alternative, **not wired into `search`** — default
behaviour is byte-identical, no promotion. Postings scan
rarest-first; scanning stops once `budget` distinct candidates
are admitted. Memory is always bounded by `budget`; scanned
work is bounded by `budget` plus duplicates/excludes seen
before the budget fills (overlap-heavy postings may still be
scanned for already-admitted keys).

Measured (synthetic, local, disjoint 3 terms x 10,000 docs,
union 30,000): budget 500 -> scanned 500, admitted 500,
truncated, 0.64 ms; budget 30,000 (exact) -> scanned 30,000,
113.91 ms. Tests pin exactness when budget covers the union
(same set/scores/matched counts as full OR), the bounded
explosion case, rarest-first admission, exclude and validation.

Limits: under truncation the admitted set is the rarest-term
prefix and scores are lower bounds; quality (recall/nDCG) is
unmeasured. No spent holdout (NFCorpus/FiQA/ArguAna/SQuAD) was
touched. Wiring into `search` or any promotion needs a
pre-registered gate on an untouched licensed/consented corpus
and Lucas's decision.
