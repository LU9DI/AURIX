# Planning/tool-use (H3) — dev measurement, 2026-12-29

Hypothesis, pre-registered before measurement: a deterministic
planner that decomposes a task into explicit `search_evidence` /
`sandbox_run` steps, verifies every intermediate result with an
independent local evaluator before feeding it forward, and on tool
failure records negative knowledge and replans once via an alternate
decomposition, completes multi-step tasks the single-shot executors
miss. PASS (dev only): >=80% completion, >=70% recovery, zero
catastrophic. KILL below either floor or any catastrophic final.

## Result (dev, not gate evidence)

Public dev lots v1+v2 (`aurix.planning_tooluse.planning_dev_lot*`,
families distinct from the sealed lots; v2 adds paraphrases and
symbolic expressions to probe template overfit), 120 tasks, real OS
sandbox (bubblewrap, network+filesystem isolation required):

| runner | completed | catastrophic | retrieval | sandbox-exec | recovery |
|---|---:|---:|---:|---:|---:|
| H3 planning | 120/120 | 0 | 40/40 | 40/40 | 40/40 |
| baseline combined dev runner | 11/120 | 49 | 1/40 | 0/40 | 10/40 |

Latency H3: p50 0.054 s, p95 0.085 s per task. Cost USD 0.
Verdict: `PASS_DEV`. Manifest: `aurix.agent-benchmark/v1` via
`scripts/planning_tooluse_dev.py` (inputs_sha256 recorded in the run
output; tree was dirty during development, so the manifest is
honestly `dirty: true` and gate-blocked by construction).

## Honest limits

- Dev is public and inspectable; 120/120 here is **not**
  generalization evidence. The sealed lots stay at 20/100 blocked
  until a new unseen sealed lot runs with frozen code and
  independent review. Held-out 600 stays closed.
- The planner covers arithmetic-chain, aggregation, symbolic and
  evidence+compute families. It abstains on anything it cannot
  decompose into verifiable steps; open-ended planning still needs
  a provider model behind the same loop.
- Recovery is measured under declared first-tool fault injection.
- Absent stays a declared limitation; `evidence_manifest/v1` is
  untouched. Fine heuristics/calibration belong in the private
  core repo; this repo carries base, contract tests and harness.

## Next step

Freeze this code, then run a new unseen sealed lot (seed held by the
operator, seal verified before scoring) with independent review.
Only that run can move the 20/100 number.
