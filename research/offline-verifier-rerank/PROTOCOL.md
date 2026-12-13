# Offline verifier re-ranking experiment (protocol only)

Status: pre-registered protocol, NOT implemented. Default generator
ordering is unchanged; the local stack e131736 is untouched. Any change
to default ordering remains Lucas's decision.

## Idea
Train/score a cheap verifier on held-out generator failures and measure
whether re-ranking the existing top-k (offline, logged candidates only)
would have picked a correct candidate more often than the current order.

## Pre-registered failure criteria (fail = do not adopt, report as-is)
- Held-out split declared before scoring; no tuning on the held-out set.
- FAIL if re-ranked top-1 accuracy <= current-order top-1 accuracy, or
  if the gain is within the pre-declared noise band (paired bootstrap CI
  includes 0), or if verifier cost exceeds the declared per-candidate
  budget, or if gains come only from scaffold/bench formulas rather than
  the declared held-out pool.
- Report per-pool results separately; no pooled headline hiding a
  regression on real-code candidates.
- Malformed records (unknown/missing fields, non-list candidates) and
  unmeasured cost reject with ValueError; missing cost is never 0.
- Held-out pools are declared via `held_out_pools` before scoring:
  undeclared-pool records reject; a declared pool with no records blocks
  adoption (`missing_pools`), never silently dropped.
- Cost budget is declared via `cost_budget` before scoring: no declared
  budget rejects with ValueError (undeclared is not unlimited); the result
  echoes `cost_budget` for audit.
- Practical-effect floor is declared via `min_gain` before scoring: no
  declared floor rejects with ValueError (undeclared is not zero); adoption
  requires `gain > min_gain` in addition to the bootstrap CI excluding 0,
  and the result echoes `min_gain` for audit.
- Bootstrap `seed`/`resamples` are declared before scoring: undeclared
  rejects with ValueError (no silent defaults to re-roll the CI post
  hoc), and the result echoes both for audit/reproduction.
- Candidate pool size is declared via `top_k` before scoring: undeclared
  rejects with ValueError, every record must carry exactly `top_k`
  candidates (mixing/expanding k post hoc inflates gain), and the result
  echoes `top_k` for audit.
- CI level is declared via `alpha` before scoring (finite, 0<alpha<1):
  undeclared/invalid rejects, quantiles are alpha/2 and 1-alpha/2, and
  the result echoes `alpha` (widening alpha post hoc is not evidence).
- Minimum pool size is declared via `min_pool_n` before scoring:
  undeclared/invalid rejects, pools below it block adoption and are
  listed in `insufficient_pools` (a tiny pool cannot clear no-regression).
- Declared alpha/resamples must resolve both CI tails
  (`alpha*resamples >= 2`); otherwise the lower quantile is just the
  minimum bootstrap and the declared alpha was never measured.
- Declared pool names must be non-blank and distinct after stripping
  whitespace ("real" vs " real " is one pool declared twice); the
  stripped name is the pool identity for records and reporting.
- Bootstrap bounds pre-declared: resamples in [100, 100000], seed in
  [0, 2^31) (bounded cost, portable reproducibility).
- Tied top scores earn no re-rank credit (current kept); choosing the
  correct tied candidate post hoc would inflate gain.
- Candidate source: slotfill search logs `candidate_records` (order,
  kind, line_index, rendered, generator `score`, oracle `correct`,
  `cost`=1 oracle execution) for every oracle-tried candidate;
  `candidate_rerank_record` converts to the evaluator shape. Prefix
  only: search stops at first correct/budget, untried candidates are
  unlabelled (never logged correct=False), and variable prefix lengths
  mean only equal-length records share a declared `top_k`. Generator
  scores are the identity baseline (gain 0), not verifier evidence;
  verifier scores/cost must be measured and substituted before scoring.
