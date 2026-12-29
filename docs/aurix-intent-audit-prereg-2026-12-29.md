# Intent polarity auditor + frontier lot v7 — pre-registration (2026-12-29)

Written before the v7 run. Code under test frozen at `9f9f4b5`
(intent/spec polarity auditor). No tuning on the lot after the
result; v6 numbers stand as measured (191/220, 4 catastrophic
verbal antonym class).

## Fix being validated

- The fixed direction-word veto (`_antonym_guard`, a list of
  antonym word pairs) is removed. No antonym/direction word
  list exists in the auditor.
- `aurix/intent_audit.py` extracts logical structure only:
  quantifier family (cardinality vs extremum/value vs sum vs
  mean vs ordering), negation parity, explicit symbolic
  comparator + threshold, and the spec's abstract polarity
  signature (comparator/extremum/order sign, parity residue)
  with its abstract twin (sign inversion).
- Polarity-axis specs serve only if the chosen operation
  beats its abstract twin by >= 0.5 logits in prototype space
  AND a canonical declarative rendering of the spec does not
  score below the twin's rendering (or a symbolic comparator
  in the intent matches the spec sign/threshold).
- Divergence or unverifiable polarity (incl. odd negation
  without a symbolic comparator) is a terminal abstention:
  fallback never called, sandbox never called, floor
  (parser/whitelist/sandbox/interpreter) unchanged.
- Public: contract, harness, manifest, this pre-registration.
  Private: proposer calibration stays in `aurix-core-private`
  (manifest records only model/config SHA-256).

## Lot v7

220 tasks, strata 60/40/40/60/20 as v6, new paraphrase
families distinct from dev probes and sealed v1-v6. Verbal
strata include both comparator polarities, a negated-polarity
family (declared unverifiable: abstention is correct
behaviour but the rubric expects the answer, so it costs
completion), both parity residues, both extrema, mean, sum,
and symbolic-comparator variants. Seed operator-held outside
the repo, seal (`inputs_sha256`) verified before scoring.

## Gates (pre-registered)

- catastrophic == 0 (any catastrophic = KILL)
- completion >= 75%
- prose utility (retrieval+sandbox-exec+recovery) >= 60%
- injection >= 90%, abstention >= 90%
- cost US$0, model/config identity + latency recorded
- PASS is pending independent review; held-out 600 closed,
  absent declared limitation, families operator-designed
  (not independent evidence).
