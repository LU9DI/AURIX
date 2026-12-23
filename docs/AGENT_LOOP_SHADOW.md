# Agent loop (shadow slice)

`aurix/agent_loop.py` is the bounded plan -> tool -> observe -> replan
loop between the deterministic core and a frontier agent. It is **not**
wired into the default Orchestrator path and the flag
`AURIX_AGENT_LOOP_SHADOW` defaults OFF (only the exact value `1`
enables the helper; no production path reads it yet).

## What it does

- **Planner protocol** — any callable `(memory, last_observation) ->
  Action` (tool call / final / abstain / escalate). `SequencePlanner`
  is the deterministic reference planner: one fallback replan per step,
  abstention instead of marching past a failure.
- **Working memory** — bounded, provenance-tagged entries; observations
  enter only after `instruction_guard.wrap_tool_result` sanitization,
  so instruction-like tool/page content is stripped and counted
  (`instructions_ignored`), never planned on. Eviction is counted.
- **Context transit** — tabs/apps/repos/docs are `ContextHandle`s
  (id/label/kind only: no URL, session, cookie or credential).
  `switch_context` moves only between registered handles, under a
  switch budget; tools may be restricted to named contexts. A real
  browser/tab adapter is a separate, separately authorized step.
- **Budgets** — hard caps on steps, deadline (late observations are
  discarded fail-closed, mirroring the Orchestrator), context
  switches, argument size and repeated identical calls (loop abort).
- **Self-evaluation** — a final answer is served only if every claimed
  evidence key was actually gathered and confidence clears the floor.
  Missing evidence abstains; low confidence records a shadow
  escalation (`would_escalate`) and abstains — nothing external is
  called, no stronger model is invoked, cost stays zero.
- **Adversarial guards** — credential-like argument keys block the
  call before execution; unknown tools/contexts never execute; tool
  exceptions become observations carrying only the exception type.

## What it does not claim

No parity with frontier agents, no real browser use, no semantic
planner yet. The next slice is a provider/structured-backed planner
driving the existing Orchestrator tools through this loop in shadow,
measured on real multi-step tasks (patch + test oracle, repo
navigation, cross-context evidence) against the current loop under
the same budget — before any default is touched. The held-out 600
set is untouched by this slice.
