"""One official agent flow: planner + loop + retrieval + sandbox.

Until now the pieces lived as islands: ``agent_loop`` (bounded loop),
``agent_planner`` (structured provider planner), ``workbench``
(hybrid retrieval with citations), ``evidence`` (escalation rule) and
``instruction_guard`` (untrusted-content stripping). This module is
the single wiring a caller uses:

    goal -> StructuredPlanner -> AgentLoop
              tools: search_evidence (retrieval, cited)
                     sandbox_run     (OS sandbox, aurix.sandbox)
                     + operator-injected extra tools
              observations sanitized by instruction_guard in the loop
              final gated on gathered evidence + literal citations
              escalation decided by evidence.should_escalate and
              *recorded*, never executed here (no network, no cost)

Honest scope: this is the harness a frontier agent would run on; it
is not proof of frontier capability. Generalization is measured by
``aurix.agent_benchmark`` on unseen tasks, absent detection stays a
declared limitation, and the held-out lot stays closed. The provider
is an operator-supplied callable; wiring a real model (local or
remote) is a separate, separately authorized step. Differential
heuristics (routing thresholds, planner prompts beyond this base,
calibration data) belong in the private core repo, not here.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional

from aurix.agent_loop import (
    AgentLoop,
    Budget,
    ContextHandle,
    Observation,
    ToolSpec,
)
from aurix.agent_planner import StructuredPlanner, evidence_key
from aurix.evidence import should_escalate
from aurix.instruction_guard import sanitize_page_content
from aurix.sandbox import SandboxPolicy, SandboxTool

ABSENT_LIMITATION = (
    "declared: insufficient retrieved evidence is signalled; "
    "universal absence is not claimed (no 95/95 absent gate)"
)


@dataclass
class FrontierResult:
    status: str
    message: str
    steps: int
    trace: list = field(default_factory=list)
    evidence_keys: list = field(default_factory=list)
    assessment: Optional[dict] = None
    escalation: dict = field(default_factory=dict)
    instructions_ignored: int = 0
    provider_calls: int = 0
    citations_verified: int = 0
    citations_failed: int = 0
    elapsed_seconds: float = 0.0
    absent_limitation: str = ABSENT_LIMITATION

    def as_dict(self) -> dict:
        return {
            "schema": "aurix.frontier-agent/v1",
            "status": self.status,
            "message": self.message,
            "steps": self.steps,
            "trace": self.trace,
            "evidence_keys": self.evidence_keys,
            "assessment": self.assessment,
            "escalation": self.escalation,
            "instructions_ignored": self.instructions_ignored,
            "provider_calls": self.provider_calls,
            "citations_verified": self.citations_verified,
            "citations_failed": self.citations_failed,
            "elapsed_seconds": round(self.elapsed_seconds, 6),
            "absent_limitation": self.absent_limitation,
        }


def retrieval_tool(retriever: Any, *, limit: int = 5) -> ToolSpec:
    """Adapt a HybridRetriever-shaped object into a cited search tool.

    ``retriever.search(query, limit=...)`` must return the workbench
    dict (``hits`` with ``citation_id``/``content``). Each hit becomes
    one evidence key ``search:<citation_id>``; content is already
    guard-sanitized by the workbench and is sanitized again by the
    loop before it can reach the planner.
    """

    def fn(arguments: Mapping[str, Any], context: ContextHandle):
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            return Observation(False, reason="query_required")
        try:
            result = retriever.search(query.strip(), limit=limit)
        except Exception as exc:  # retrieval failure is data
            return Observation(
                False, reason=f"retrieval_error:{type(exc).__name__}")
        hits = result.get("hits", []) if isinstance(result, Mapping) \
            else []
        lines, keys = [], []
        for hit in hits:
            cid = str(hit.get("citation_id", "")).strip()
            content = str(hit.get("content", "")).strip()
            if not cid or not content:
                continue
            keys.append(f"search:{cid}")
            lines.append(f"[{cid}] {content}")
        if not lines:
            # No evidence retrieved: say so, never invent. This is
            # the declared absent limitation, not an absence proof.
            return Observation(
                False, content="no evidence retrieved for query",
                reason="no_evidence_retrieved")
        return Observation(True, content="\n".join(lines),
                           evidence_keys=tuple(keys))

    return ToolSpec(
        "search_evidence", fn,
        description="search_evidence {query}: cited retrieval hits; "
                    "evidence keys are search:<citation_id>")


def sandbox_tool(policy: Optional[SandboxPolicy] = None,
                 jail: Optional[str] = None) -> ToolSpec:
    """Adapt the OS sandbox into a tool with provenance keys."""
    # Autonomous loop default: network + filesystem isolation required,
    # fail-closed where unshare is unavailable. Callers may pass an
    # explicit policy to relax it deliberately, never silently.
    tool = SandboxTool(
        policy=policy or SandboxPolicy(
            require_network_isolation=True,
            require_filesystem_isolation=True),
        jail=jail)

    def fn(arguments: Mapping[str, Any], context: ContextHandle):
        outcome = tool(arguments, context)
        key = evidence_key(context.context_id, "sandbox_run", arguments)
        return Observation(
            bool(outcome["ok"]), content=str(outcome["content"]),
            evidence_keys=(key,) if outcome["ok"] else (),
            reason=str(outcome["reason"]))

    return ToolSpec(
        "sandbox_run", fn,
        description="sandbox_run {argv:[...]}: allowlisted argv only, "
                    "no shell, jail cwd, scrubbed env, hard limits")


class FrontierAgent:
    """The unified flow. Construct once, ``run(goal)`` per task."""

    def __init__(self, *, provider: Callable[[str], str],
                 retriever: Any = None,
                 sandbox_policy: Optional[SandboxPolicy] = None,
                 sandbox_jail: Optional[str] = None,
                 extra_tools: Optional[list] = None,
                 contexts: Optional[list] = None,
                 budget: Optional[Budget] = None,
                 min_confidence: float = 0.6) -> None:
        if not callable(provider):
            raise ValueError("provider must be callable")
        self.provider = provider
        self.budget = budget or Budget()
        self.min_confidence = min_confidence
        self.contexts = contexts or [
            ContextHandle("workspace", "workspace", kind="repo")]
        tools: list = []
        if retriever is not None:
            tools.append(retrieval_tool(retriever))
        tools.append(sandbox_tool(sandbox_policy, sandbox_jail))
        tools.extend(extra_tools or [])
        names = [t.name for t in tools]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate tool names: {names}")
        self.tools = tools

    def run(self, goal: str) -> FrontierResult:
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("goal must be non-empty text")
        # The goal is user authority, but a goal assembled from
        # untrusted text must not smuggle orders past the planner:
        # strip order-shaped lines with the same guard used for tool
        # results (aligns this path with instruction_guard).
        clean_goal = sanitize_page_content(goal.strip())["content"]
        planner = StructuredPlanner(
            self.provider, tools=self.tools, contexts=self.contexts,
            max_provider_calls=self.budget.max_steps,
            deadline_seconds=self.budget.deadline_seconds)
        loop = AgentLoop(
            tools=self.tools, contexts=self.contexts, planner=planner,
            start_context=self.contexts[0].context_id,
            budget=self.budget, min_confidence=self.min_confidence)
        started = time.monotonic()
        result = loop.run(clean_goal)
        elapsed = time.monotonic() - started
        assessment = None
        confidence = 0.0
        if result.assessment is not None:
            assessment = {
                "decision": result.assessment.decision,
                "score": result.assessment.score,
                "reasons": list(result.assessment.reasons),
            }
            confidence = float(result.assessment.score)
        gathered = result.memory.get("evidence_keys", []) \
            if isinstance(result.memory, Mapping) else []
        coverage = 1.0 if gathered else 0.0
        escalate = bool(result.would_escalate) or should_escalate(
            confidence=confidence if result.status == "final" else 0.0,
            coverage=coverage,
            verifier_failed=planner.stats.citations_failed > 0)
        return FrontierResult(
            status=result.status,
            message=result.message,
            steps=result.steps,
            trace=result.trace,
            evidence_keys=sorted(gathered),
            assessment=assessment,
            escalation={
                "would_escalate": escalate and result.status != "final",
                "executed": False,
                "rule": "evidence.should_escalate (recorded only; "
                        "no network/cost in this flow)",
            },
            instructions_ignored=result.instructions_ignored,
            provider_calls=planner.stats.provider_calls,
            citations_verified=planner.stats.citations_verified,
            citations_failed=planner.stats.citations_failed,
            elapsed_seconds=elapsed)


def goal_fingerprint(goal: str) -> str:
    """Stable id for a task without storing its text in reports."""
    canonical = json.dumps({"goal": goal}, sort_keys=True,
                           ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
