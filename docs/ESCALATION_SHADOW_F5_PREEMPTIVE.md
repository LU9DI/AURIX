# Escalation shadow + F5 tool guard + preemptive deadline

Three slices, all fail-closed. No promotion claim, no held-out tuning:
the held-out 600 set is untouched by this change and must not be used
to tune thresholds, budgets, or encoder choice. Promotion and shadow
activation are separate gates for Lucas (fresh blind batch first).

## 1. Escalation router (`aurix/evaluation/escalation_router.py`)

- Flag `AURIX_ESCALATION_SHADOW=1`, default OFF: loader never invoked,
  served ranking is the baseline, byte for byte.
- Pre-declared criterion, frozen in code: escalation is considered only
  on core abstention or confidence `< 0.35`. No signal / invalid
  confidence / confident core / guarded query never escalate.
- Encoder plugável via lazy loader `candidate(query) -> ids` (current
  distiluse INT8 plugs in there). `bge-m3`, `multilingual-e5-large`
  and `hpsi` are declared slots only: selecting one fail-closes
  without loading or running anything. No GPU work in this slice.
- Declared budgets, enforced fail-closed with measured values:
  latency `<= 500 ms` and peak-RSS growth `<= 0.4 GiB` per escalation;
  over-budget shadow results are discarded and counted. The candidate
  runs synchronously in-process, so over-budget is detected after
  return, not preempted (residue; see slice 3 for the primitive).
- Shadow never alters the served ranking, flag on or off. Telemetry is
  aggregate only, no query/doc text. Local measurement with a fake
  candidate (router overhead only, NOT encoder latency/quality):
  200 escalations, mean 0.0003 ms, max 0.0017 ms, peak RSS
  15,679,488 bytes, RSS growth 0.

## 2. F5 tool/file-read guard (`wrap_tool_result`, orchestrator wiring)

- Every tool result (read_file, search_text, read_public_url, peer
  answers, errors) is sanitized before entering the next prompt:
  JSON is cleaned recursively (values and keys, line by line) and
  re-serialized; embedded order lines are replaced without echo.
- The payload is delimited as data; forged delimiter sequences inside
  the payload are neutralized, so content cannot close its own block
  or fake a continuation. Stripped count lands in the trace as
  `tool_instructions_ignored`. Benign evidence/citations survive.
- Limit, stated plainly: detection is the existing pattern guard, not
  a claim of catching every phrasing; the delimiter + data framing is
  the second layer, and tool allowlists/policy remain the hard wall.

## 3. Preemptive deadline (`aurix/preemptive_deadline.py`)

- `run_preemptive(fn, timeout)` runs the callable in an isolated
  worker; on timeout it terminates (SIGTERM), then kills (SIGKILL)
  after the grace period. Elapsed/kill/violation are measured.
  Timeout 0 never starts and counts no violation (same semantics as
  the cooperative deadline); a cut-off worker counts exactly one.
- Orchestrator opt-in `preemptive_deadline=True` (default OFF) applies
  it to provider and tool units when a deadline is set. Default
  behavior is unchanged cooperative deadline. Residues: parent-side
  provider/tool state is not mutated by the child, side effects
  already performed are not rolled back, worker errors surface as
  `RuntimeError` with the original type/message, and
  memory/knowledge retrieval remains cooperative.
- Local measurement: a 30 s stuck worker with a 0.2 s budget was
  terminated in 0.202 s (exitcode -15, 1 violation); a
  SIGTERM-ignoring worker is SIGKILLed in tests.
