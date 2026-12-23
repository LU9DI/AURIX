"""Bounded agent loop: plan -> tool -> observe -> replan, shadow-first.

This is the central slice between the deterministic core and a frontier
agent: an explicit planner drives tools across registered contexts
(tabs/apps/repos/docs as *handles only*), every observation is sanitized
as untrusted data before it enters working memory, and a final answer
is only served after self-evaluation against the evidence actually
gathered. Low confidence or missing evidence abstains; escalation is
recorded in shadow and never executed here.

Safety contract (fail-closed, zero cost by construction):
- No browser, no network, no credentials: contexts are opaque handles
  and tools are local callables supplied by the operator. A real tab
  adapter is a separate, separately authorized integration.
- Credential-like argument keys (token/password/cookie/...) block the
  tool call before execution; unknown tools/contexts never execute.
- Step, time, context-switch, argument-size and memory budgets are
  hard caps. A tool result that returns after the deadline is
  discarded, mirroring the Orchestrator's cooperative deadline.
- Repeated identical tool calls abort as a loop instead of spinning.
- ``AURIX_AGENT_LOOP_SHADOW`` defaults OFF; nothing in the default
  Orchestrator path imports or enables this module.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional

from aurix.instruction_guard import wrap_tool_result

FLAG = "AURIX_AGENT_LOOP_SHADOW"
SWITCH_TOOL = "switch_context"
_MAX_ARGUMENT_CHARS = 8000
_CREDENTIAL_MARKERS = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "private_key",
)


def agent_loop_shadow_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """Shadow flag, default OFF; only the exact value ``1`` enables it."""
    return (env if env is not None else os.environ).get(FLAG, "") == "1"


@dataclass(frozen=True)
class Budget:
    max_steps: int = 12
    deadline_seconds: Optional[float] = 60.0
    max_context_switches: int = 6
    max_repeated_calls: int = 2

    def __post_init__(self) -> None:
        if isinstance(self.max_steps, bool) or not 1 <= int(self.max_steps) <= 50:
            raise ValueError("max_steps must be between 1 and 50")
        if self.deadline_seconds is not None:
            value = float(self.deadline_seconds)
            if isinstance(self.deadline_seconds, bool) or not math.isfinite(value) or value < 0:
                raise ValueError("deadline_seconds must be finite and >= 0, or None")
        if not 0 <= int(self.max_context_switches) <= 50:
            raise ValueError("max_context_switches must be between 0 and 50")
        if not 1 <= int(self.max_repeated_calls) <= 10:
            raise ValueError("max_repeated_calls must be between 1 and 10")


@dataclass(frozen=True)
class ContextHandle:
    """A tab/app/repo/doc the agent may move between. Handle only:
    carrying no URL, session, cookie or credential of any kind."""

    context_id: str
    label: str
    kind: str = "tab"

    def __post_init__(self) -> None:
        if not self.context_id.strip() or not self.label.strip():
            raise ValueError("context_id and label must not be empty")


@dataclass(frozen=True)
class Observation:
    ok: bool
    content: str = ""
    evidence_keys: tuple = ()
    reason: str = ""
    instructions_ignored: int = 0


@dataclass(frozen=True)
class Action:
    kind: str  # tool | final | abstain | escalate
    tool: str = ""
    arguments: Mapping[str, Any] = field(default_factory=dict)
    message: str = ""
    confidence: Optional[float] = None
    evidence_keys: tuple = ()  # evidence a final answer claims to rest on

    @classmethod
    def tool_call(cls, tool: str, arguments: Optional[Mapping[str, Any]] = None) -> "Action":
        return cls("tool", tool=tool, arguments=dict(arguments or {}))

    @classmethod
    def switch(cls, context_id: str) -> "Action":
        return cls.tool_call(SWITCH_TOOL, {"context_id": context_id})

    @classmethod
    def final(cls, message: str, *, confidence: float, evidence_keys: tuple = ()) -> "Action":
        return cls(
            "final", message=message, confidence=confidence, evidence_keys=tuple(evidence_keys)
        )

    @classmethod
    def abstain(cls, reason: str = "") -> "Action":
        return cls("abstain", message=reason)

    @classmethod
    def escalate(cls, reason: str = "") -> "Action":
        return cls("escalate", message=reason)


@dataclass(frozen=True)
class ToolSpec:
    """A local tool. ``fn(arguments, context) -> Observation | str | dict``.

    ``contexts=None`` allows every registered context; otherwise the
    tool only runs while the agent is in one of the named contexts.
    """

    name: str
    fn: Callable[[Mapping[str, Any], ContextHandle], Any]
    contexts: Optional[frozenset] = None
    description: str = ""


class WorkingMemory:
    """Bounded, provenance-tagged memory for one run.

    Observations enter only after sanitization. When the entry cap is
    hit the oldest observation is evicted (goal/plan entries are kept)
    and the eviction is counted, never silent.
    """

    def __init__(self, goal: str, *, max_entries: int = 64, max_chars: int = 4000) -> None:
        if not goal.strip():
            raise ValueError("goal must not be empty")
        if not 4 <= int(max_entries) <= 1000:
            raise ValueError("max_entries must be between 4 and 1000")
        self.goal = goal.strip()
        self.max_entries = int(max_entries)
        self.max_chars = int(max_chars)
        self.entries: list = []
        self.evicted = 0
        self._seq = 0
        self.add("goal", "", self.goal)

    def add(
        self,
        kind: str,
        context_id: str,
        content: str,
        *,
        ok: bool = True,
        evidence_keys: tuple = (),
    ) -> None:
        self._seq += 1
        self.entries.append(
            {
                "seq": self._seq,
                "kind": kind,
                "context": context_id,
                "ok": bool(ok),
                "content": str(content)[: self.max_chars],
                "evidence_keys": list(evidence_keys),
            }
        )
        while len(self.entries) > self.max_entries:
            for index, entry in enumerate(self.entries):
                if entry["kind"] == "observation":
                    del self.entries[index]
                    self.evicted += 1
                    break
            else:
                break

    def evidence_keys(self) -> set:
        keys = set()
        for entry in self.entries:
            if entry["kind"] == "observation" and entry["ok"]:
                keys.update(entry["evidence_keys"])
        return keys

    def text(self) -> str:
        return "\n".join(entry["content"] for entry in self.entries)

    def snapshot(self) -> dict:
        return {
            "goal": self.goal,
            "entries": [dict(entry) for entry in self.entries],
            "evidence_keys": sorted(self.evidence_keys()),
            "evicted": self.evicted,
        }


@dataclass(frozen=True)
class SelfAssessment:
    decision: str  # accept | abstain | escalate_shadow
    score: float
    reasons: tuple = ()


def evaluate_final(
    action: Action, memory: WorkingMemory, *, min_confidence: float = 0.6
) -> SelfAssessment:
    """Gate a final answer on gathered evidence and stated confidence.

    Missing claimed evidence abstains (the answer would be ungrounded);
    complete evidence with low confidence escalates in shadow instead
    of being served as certain.
    """
    if not 0.0 < float(min_confidence) <= 1.0:
        raise ValueError("min_confidence must be in (0, 1]")
    claimed = set(action.evidence_keys)
    gathered = memory.evidence_keys()
    missing = sorted(claimed - gathered)
    confidence = action.confidence
    if confidence is None or isinstance(confidence, bool) or not math.isfinite(float(confidence)):
        confidence = 0.0
    confidence = min(1.0, max(0.0, float(confidence)))
    if not action.message.strip():
        return SelfAssessment("abstain", 0.0, ("empty_final",))
    if missing:
        return SelfAssessment("abstain", confidence / 2, (f"missing_evidence:{','.join(missing)}",))
    if confidence < min_confidence:
        return SelfAssessment("escalate_shadow", confidence, ("low_confidence",))
    return SelfAssessment("accept", confidence, ("evidence_complete",))


# Planner protocol: (memory, last observation or None) -> next Action.
Planner = Callable[[WorkingMemory, Optional[Observation]], Action]


class SequencePlanner:
    """Deterministic plan with one fallback (replan) per step.

    A failed observation triggers that step's fallback action once;
    a failed fallback, or a failure with no fallback, abstains rather
    than marching on as if the step had succeeded. When the plan is
    exhausted, ``final`` builds the closing action from memory.
    """

    def __init__(
        self,
        actions: list,
        *,
        final: Optional[Callable[[WorkingMemory], Action]] = None,
        fallbacks: Optional[Mapping[int, Action]] = None,
    ) -> None:
        self.actions = list(actions)
        self.final = final
        self.fallbacks = dict(fallbacks or {})
        self.replans = 0
        self._index = 0
        self._last_was_fallback = False
        self._used_fallbacks: set = set()

    def __call__(self, memory: WorkingMemory, last: Optional[Observation]) -> Action:
        if last is not None and not last.ok:
            failed_index = self._index - 1
            if self._last_was_fallback:
                return Action.abstain(f"fallback_failed:{last.reason or 'tool_error'}")
            fallback = self.fallbacks.get(failed_index)
            if fallback is None or failed_index in self._used_fallbacks:
                return Action.abstain(f"step_failed:{last.reason or 'tool_error'}")
            self._used_fallbacks.add(failed_index)
            self._last_was_fallback = True
            self.replans += 1
            return fallback
        self._last_was_fallback = False
        if self._index >= len(self.actions):
            if self.final is None:
                return Action.abstain("plan_exhausted")
            return self.final(memory)
        action = self.actions[self._index]
        self._index += 1
        return action


@dataclass
class LoopResult:
    status: str
    message: str
    steps: int
    trace: list = field(default_factory=list)
    memory: dict = field(default_factory=dict)
    assessment: Optional[SelfAssessment] = None
    context_path: list = field(default_factory=list)
    deadline_violations: int = 0
    would_escalate: bool = False
    instructions_ignored: int = 0
    replans: int = 0


def _has_credential_key(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            normalized = str(key).casefold().replace("-", "_")
            if any(marker in normalized for marker in _CREDENTIAL_MARKERS):
                return True
            if _has_credential_key(item):
                return True
    elif isinstance(value, (list, tuple)):
        return any(_has_credential_key(item) for item in value)
    return False


class AgentLoop:
    """Plan -> tool -> observe -> replan under hard budgets.

    Escalation is shadow-only: the loop records ``would_escalate`` and
    abstains; it never calls a stronger model, a peer or the network.
    """

    def __init__(
        self,
        *,
        tools: list,
        contexts: list,
        planner: Planner,
        start_context: str,
        budget: Optional[Budget] = None,
        min_confidence: float = 0.6,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.budget = budget or Budget()
        self.planner = planner
        self.min_confidence = min_confidence
        self.clock = clock
        self.contexts = {}
        for context in contexts:
            if context.context_id in self.contexts:
                raise ValueError(f"duplicate context: {context.context_id}")
            self.contexts[context.context_id] = context
        if start_context not in self.contexts:
            raise ValueError(f"unknown start context: {start_context}")
        self.start_context = start_context
        self.tools = {}
        for tool in tools:
            if tool.name == SWITCH_TOOL:
                raise ValueError(f"{SWITCH_TOOL} is reserved")
            if tool.name in self.tools:
                raise ValueError(f"duplicate tool: {tool.name}")
            if tool.contexts is not None and not set(tool.contexts) <= set(self.contexts):
                raise ValueError(f"tool {tool.name} names an unregistered context")
            self.tools[tool.name] = tool

    def _dispatch(
        self, action: Action, current: ContextHandle, switches: int
    ) -> tuple:
        """Return (observation, new_current, switches). Blocked calls
        return a failed observation; the tool never executes."""
        arguments = action.arguments
        if not isinstance(arguments, Mapping):
            return Observation(False, reason="arguments_not_object"), current, switches
        try:
            encoded = json.dumps(dict(arguments), sort_keys=True, default=str)
        except (TypeError, ValueError):
            return Observation(False, reason="arguments_not_serializable"), current, switches
        if len(encoded) > _MAX_ARGUMENT_CHARS:
            return Observation(False, reason="arguments_too_large"), current, switches
        if _has_credential_key(arguments):
            return Observation(False, reason="credential_argument_blocked"), current, switches
        if action.tool == SWITCH_TOOL:
            target_id = arguments.get("context_id")
            if not isinstance(target_id, str) or target_id not in self.contexts:
                return Observation(False, reason="unknown_context"), current, switches
            if target_id == current.context_id:
                return Observation(True, content=f"already in {target_id}"), current, switches
            if switches >= self.budget.max_context_switches:
                return Observation(False, reason="context_switch_budget"), current, switches
            target = self.contexts[target_id]
            return (
                Observation(True, content=f"moved to {target.label} ({target.kind})"),
                target,
                switches + 1,
            )
        tool = self.tools.get(action.tool)
        if tool is None:
            return Observation(False, reason="unknown_tool"), current, switches
        if tool.contexts is not None and current.context_id not in tool.contexts:
            return Observation(False, reason="tool_not_allowed_in_context"), current, switches
        try:
            raw = tool.fn(dict(arguments), current)
        except Exception as exc:  # tool failure is an observation, not a crash
            return Observation(False, reason=f"tool_error:{type(exc).__name__}"), current, switches
        if isinstance(raw, Observation):
            return raw, current, switches
        if isinstance(raw, Mapping):
            return (
                Observation(
                    bool(raw.get("ok", True)),
                    content=str(raw.get("content", "")),
                    evidence_keys=tuple(raw.get("evidence_keys", ())),
                    reason=str(raw.get("reason", "")),
                ),
                current,
                switches,
            )
        return Observation(True, content=str(raw)), current, switches

    def run(self, goal: str) -> LoopResult:
        memory = WorkingMemory(goal)
        current = self.contexts[self.start_context]
        context_path = [current.context_id]
        switches = 0
        trace: list = []
        seen_calls: Counter = Counter()
        last: Optional[Observation] = None
        instructions_ignored = 0
        started = self.clock()
        deadline_at = (
            None
            if self.budget.deadline_seconds is None
            else started + float(self.budget.deadline_seconds)
        )

        def finish(status: str, message: str, steps: int, **extra: Any) -> LoopResult:
            return LoopResult(
                status=status,
                message=message,
                steps=steps,
                trace=trace,
                memory=memory.snapshot(),
                context_path=list(context_path),
                instructions_ignored=instructions_ignored,
                replans=getattr(self.planner, "replans", 0),
                **extra,
            )

        for step in range(1, self.budget.max_steps + 1):
            if deadline_at is not None and self.clock() >= deadline_at:
                return finish("abstained_deadline", "", step - 1)
            action = self.planner(memory, last)
            if not isinstance(action, Action):
                return finish("abstained_invalid_action", "", step - 1)
            if action.kind == "final":
                assessment = evaluate_final(
                    action, memory, min_confidence=self.min_confidence
                )
                trace.append({"step": step, "kind": "final", "decision": assessment.decision})
                if assessment.decision == "accept":
                    return finish("final", action.message, step, assessment=assessment)
                if assessment.decision == "escalate_shadow":
                    return finish(
                        "abstained_escalation_shadow",
                        "",
                        step,
                        assessment=assessment,
                        would_escalate=True,
                    )
                return finish("abstained_self_eval", "", step, assessment=assessment)
            if action.kind == "abstain":
                trace.append({"step": step, "kind": "abstain", "reason": action.message})
                return finish("abstained_planner", "", step)
            if action.kind == "escalate":
                trace.append({"step": step, "kind": "escalate_shadow", "reason": action.message})
                return finish("abstained_escalation_shadow", "", step, would_escalate=True)
            if action.kind != "tool":
                return finish("abstained_invalid_action", "", step - 1)

            fingerprint = json.dumps(
                {"tool": action.tool, "arguments": dict(action.arguments)},
                sort_keys=True,
                default=str,
            )
            seen_calls[fingerprint] += 1
            if seen_calls[fingerprint] > self.budget.max_repeated_calls:
                trace.append({"step": step, "kind": "loop_detected", "tool": action.tool})
                return finish("abstained_loop", "", step - 1)

            observation, new_current, switches = self._dispatch(action, current, switches)
            if deadline_at is not None and self.clock() >= deadline_at:
                # Late observation is discarded fail-closed: not stored,
                # not planned on, no final answer built from it.
                trace.append({"step": step, "kind": "tool", "tool": action.tool,
                              "deadline_exceeded": True})
                return finish("abstained_deadline", "", step, deadline_violations=1)
            if new_current.context_id != current.context_id:
                current = new_current
                context_path.append(current.context_id)
            wrapped = wrap_tool_result(action.tool, observation.content)
            instructions_ignored += wrapped["instructions_ignored"]
            sanitized = Observation(
                observation.ok,
                content=wrapped["content"],
                evidence_keys=observation.evidence_keys,
                reason=observation.reason,
                instructions_ignored=wrapped["instructions_ignored"],
            )
            memory.add(
                "observation",
                current.context_id,
                sanitized.content,
                ok=sanitized.ok,
                evidence_keys=sanitized.evidence_keys,
            )
            trace.append(
                {
                    "step": step,
                    "kind": "tool",
                    "tool": action.tool,
                    "context": current.context_id,
                    "ok": sanitized.ok,
                    "reason": sanitized.reason,
                    "instructions_ignored": sanitized.instructions_ignored,
                }
            )
            last = sanitized
        return finish("abstained_step_limit", "", self.budget.max_steps)
