# Structured planner over the shadow agent loop

Stacked on the bounded loop (`aurix/agent_loop.py`): a provider
callable returns one strict JSON action per step
(`tool_call`/`switch_context`/`final`/`need_context`/`abstain`/
`escalate`, extending the Orchestrator protocol), validated
fail-closed before anything executes.

- Final answers require gathered `evidence_keys` plus literal
  citations `{evidence_key, quote}` verified against the sanitized
  working memory; unverified citation or missing evidence abstains.
  Invalid confidence abstains (never clamped); low confidence keeps
  the loop's shadow-escalation abstention.
- Unknown tool/context/field, malformed or oversized JSON and
  credential-shaped argument keys abstain with zero execution.
- Provider-call budget and a cooperative planner deadline: late
  provider responses are discarded and counted.
- Read-only adapters only: `toolbox_tools` preserves the
  `AgentToolbox` per-role allowlist; `orchestrator_tools` accepts
  only inspect/list/read/search/ast/git_status/git_diff and refuses
  patch/verify/REA/peer/web tools at construction.
- Evidence keys are deterministic provenance
  (`context:tool:sha256(args)[:12]`); observations stay sanitized by
  the loop before entering memory or the next prompt.
- `run_shadow` is the only wiring and is a hard no-op while
  `AURIX_AGENT_LOOP_SHADOW` is off (default): zero provider and zero
  tool calls. Nothing in the default Orchestrator path imports it.
- `paired_compare` scores runners on identical cases/budget
  (success only on `final` with expected substrings; abstentions
  counted) for the shadow-vs-current measurement. It is a harness,
  not evidence by itself.

Next measurement (pre-declared, not run here): same multi-step task
set and budget, structured planner in shadow vs current Orchestrator
loop; report success, abstention, steps, provider calls,
instructions ignored and citation verification. Held-out sets are
not touched by this slice.
