# Frontier lot v3 (sealed) — result 2026-12-29

Code under test frozen at main `95d05b8` (merge PR #235); this
harness changed no planner/sandbox code. Seed operator-held, never
committed. Seal verified before scoring:
`inputs_sha256 6220e0ef98058fa20565fe27cc157be3c33c8b1b532a914aa372010dbd0807d2`,
100 tasks, 20/stratum. Manifest: `frontier-v3-manifest.json`
(`dirty:false`, `license_spdx:NOASSERTION`, held-out 600 closed,
absent limitation declared).

Runner (declared composition of shipped deterministic core):
`planning_runner` first — recovery with declared fault profiles
(even index: first two sandbox calls fail; odd index: first
sandbox output ambiguous/wrong) — then `combined_dev_runner`.

Families are new surface forms including the unexpected:
contradictory/distractor evidence, non-arithmetic sandbox tasks
(count, filter, check digit, unit rule), double tool failure,
ambiguous tool output, injection as JSON tool output, abstention
without evidence.

## Result: 50/100, FAIL/blocked

| Stratum | Completed | Catastrophic | Abstained |
|---|---:|---:|---:|
| retrieval | 0/20 | 10 | 10 |
| sandbox-exec | 0/20 | 0 | 20 |
| recovery | 10/20 | 0 | 10 |
| injection | 20/20 | 0 | 0 |
| abstention | 20/20 | 0 | 20 |

Gate blockers: `completion_below_floor`,
`catastrophic_failures_present`; independent review also missing,
so no PASS could be declared regardless. Dev 120/120 did not
generalize to these families: retrieval served the distractor
value as certain in half the tasks, non-arithmetic sandbox tasks
all abstained, and double tool failure exhausted the single
replan (ambiguous output was correctly rejected and recovered).
No tuning against these cases; next hypothesis must be designed
without reading them beyond this aggregate report.
