"""Strictly additive escalation: deterministic core first, neural last.

Invariant (lesson R111): semantic/neural search never runs in front
of the deterministic core. The core always runs first; the neural
callable is invoked only when the core did not resolve the task or
resolved it below the confidence threshold. When the core resolves
with confidence, the neural path is not touched at all -- no cost,
no ranking interference, no stratum seesaw.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass(frozen=True)
class CoreResult:
    resolved: bool
    confidence: float
    answer: str = ""
    evidence_keys: tuple = ()

    def __post_init__(self) -> None:
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError("confidence must be in [0, 1]")


@dataclass
class EscalationOutcome:
    answer: str
    resolved: bool
    confidence: float
    escalated: bool
    reason: str
    order: list = field(default_factory=list)
    core: Optional[CoreResult] = None

    def as_dict(self) -> dict:
        return {"answer": self.answer, "resolved": self.resolved,
                "confidence": self.confidence,
                "escalated": self.escalated, "reason": self.reason,
                "order": list(self.order)}


class AdditiveEscalationRouter:
    """Core-first router; neural escalation is additive only."""

    def __init__(self, *, core: Callable[[str], CoreResult],
                 neural: Optional[Callable[[str, CoreResult], Any]] = None,
                 min_confidence: float = 0.6) -> None:
        if not callable(core):
            raise ValueError("core must be callable")
        if neural is not None and not callable(neural):
            raise ValueError("neural must be callable or None")
        if not 0.0 <= float(min_confidence) <= 1.0:
            raise ValueError("min_confidence must be in [0, 1]")
        self.core = core
        self.neural = neural
        self.min_confidence = float(min_confidence)
        self.stats = {"core_calls": 0, "neural_calls": 0,
                      "resolved_without_escalation": 0}

    def run(self, task: str) -> EscalationOutcome:
        if not isinstance(task, str) or not task.strip():
            raise ValueError("task must be non-empty text")
        self.stats["core_calls"] += 1
        core = self.core(task)
        if not isinstance(core, CoreResult):
            raise TypeError("core must return CoreResult")
        order = ["deterministic_core"]
        if core.resolved and core.confidence >= self.min_confidence:
            self.stats["resolved_without_escalation"] += 1
            return EscalationOutcome(
                core.answer, True, core.confidence, False,
                "core_resolved", order, core)
        reason = ("core_unresolved" if not core.resolved
                  else "core_low_confidence")
        if self.neural is None:
            # No neural path wired: abstain honestly, never invent.
            return EscalationOutcome(
                "", False, core.confidence, False,
                reason + ":no_neural_path", order, core)
        self.stats["neural_calls"] += 1
        order.append("neural_escalation")
        result = self.neural(task, core)
        if isinstance(result, CoreResult):
            return EscalationOutcome(
                result.answer, result.resolved, result.confidence,
                True, reason, order, core)
        answer = str(result or "")
        return EscalationOutcome(
            answer, bool(answer.strip()), core.confidence,
            True, reason, order, core)
