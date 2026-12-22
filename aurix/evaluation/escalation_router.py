"""Semantic/neural escalation router, shadow-only, flag default OFF.

Pre-declared criterion (frozen in code, not tuned on any held-out set):
escalation is *considered* only when the deterministic core abstains or
reports confidence below ``LOW_CONFIDENCE_THRESHOLD``.  Even then the
served ranking is ALWAYS the baseline, unchanged: this router only
records aggregate telemetry and (for offline evaluation) the shadow ids
it would have produced.  Promotion is a separate gate decided by Lucas
on a fresh blind batch; nothing here promotes, and the held-out 600 set
must not be used to tune the threshold, budgets, or encoder choice.

Encoder is pluggable via a lazy loader returning ``candidate(query) ->
Sequence[id]`` (the current distiluse INT8 candidate plugs in that way).
Stronger encoders (bge-m3, multilingual-e5-large) and the future .hpsi
encoder are declared slots only: selecting one fail-closes without
loading or running anything, and no GPU work happens here.

Budgets are declared caps, enforced fail-closed: a shadow run whose
measured latency or measured peak-RSS growth exceeds its budget is
discarded (baseline served, violation counted).  The candidate runs
synchronously in-process, so an over-budget run is detected after it
returns, not preempted; ``aurix.preemptive_deadline`` is the preemptive
primitive for callables that can run in an isolated worker.  Telemetry
is aggregate only: no query text or document content is stored.
"""

from __future__ import annotations

import math
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Mapping, Optional, Sequence

from aurix.evaluation.semantic_shadow import guard_reason

FLAG = "AURIX_ESCALATION_SHADOW"

# Frozen pre-declared criterion/budgets. Changing any of these is a new
# hypothesis: it needs its own blind evaluation, never held-out tuning.
LOW_CONFIDENCE_THRESHOLD = 0.35
DEFAULT_MAX_LATENCY_MS = 500.0
DEFAULT_MAX_RSS_GROWTH_BYTES = int(0.4 * 1024**3)  # existing 0.4 GiB gate


def escalation_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    return (env if env is not None else os.environ).get(FLAG, "") == "1"


def rss_peak_bytes() -> Optional[int]:
    """Measured peak RSS of this process, or None where unavailable."""
    try:
        import resource
    except ImportError:  # pragma: no cover - non-POSIX
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if peak <= 0:
        return None
    # ru_maxrss is KiB on Linux, bytes on macOS.
    return int(peak if sys.platform == "darwin" else peak * 1024)


@dataclass(frozen=True)
class EncoderSlot:
    name: str
    available: bool
    requires_gpu: bool
    note: str


ENCODER_SLOTS: Mapping[str, EncoderSlot] = {
    "distiluse-int8": EncoderSlot(
        "distiluse-int8", True, False,
        "current candidate; supplied by caller via lazy loader",
    ),
    "bge-m3": EncoderSlot(
        "bge-m3", False, True,
        "declared slot only; GPU evaluation is a separate gate, not run here",
    ),
    "multilingual-e5-large": EncoderSlot(
        "multilingual-e5-large", False, True,
        "declared slot only; GPU evaluation is a separate gate, not run here",
    ),
    "hpsi": EncoderSlot(
        "hpsi", False, False,
        "declared slot only; future own encoder, no implementation here",
    ),
}


@dataclass
class EscalationTelemetry:
    decisions: int = 0
    skipped_disabled: int = 0
    skipped_confident: int = 0
    skipped_no_signal: int = 0
    skipped_slot_unavailable: int = 0
    skipped_guard: dict = field(default_factory=dict)
    escalations: int = 0
    would_change_top10: int = 0
    overlap_top10_total: int = 0
    errors: int = 0
    loader_calls: int = 0
    latency_budget_violations: int = 0
    rss_budget_violations: int = 0
    latency_ms_total: float = 0.0
    latency_ms_max: float = 0.0
    rss_peak_bytes_max: Optional[int] = None
    rss_growth_bytes_max: Optional[int] = None

    def snapshot(self) -> dict:
        return {
            **self.__dict__,
            "skipped_guard": dict(self.skipped_guard),
            "mean_overlap_top10": (
                self.overlap_top10_total / self.escalations
                if self.escalations else None
            ),
            "mean_latency_ms": (
                self.latency_ms_total / self.escalations
                if self.escalations else None
            ),
        }


@dataclass(frozen=True)
class EscalationResult:
    """``served_ids`` is always the baseline; shadow ids are eval-only."""

    served_ids: list
    escalated: bool
    reason: str
    shadow_ids: Optional[tuple] = None


class EscalationRouter:
    """Shadow escalation over the deterministic core.

    ``loader`` is a zero-arg callable returning ``candidate(query) ->
    Sequence[id]``; invoked lazily, at most once, only when the flag is
    on, the slot is available, the query passes the input guard, and
    the pre-declared abstention/low-confidence criterion is met.  Any
    failure is fail-closed: baseline served, error counted, loader not
    retried.
    """

    def __init__(
        self,
        loader: Optional[Callable] = None,
        *,
        slot: str = "distiluse-int8",
        env: Optional[Mapping[str, str]] = None,
        max_latency_ms: float = DEFAULT_MAX_LATENCY_MS,
        max_rss_growth_bytes: int = DEFAULT_MAX_RSS_GROWTH_BYTES,
        low_confidence_threshold: float = LOW_CONFIDENCE_THRESHOLD,
    ):
        if slot not in ENCODER_SLOTS:
            raise ValueError(f"unknown encoder slot: {slot!r}")
        for name, value in (
            ("max_latency_ms", max_latency_ms),
            ("low_confidence_threshold", low_confidence_threshold),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite number >= 0")
        if not 0.0 <= float(low_confidence_threshold) <= 1.0:
            raise ValueError("low_confidence_threshold must be within [0, 1]")
        if isinstance(max_rss_growth_bytes, bool) \
                or not isinstance(max_rss_growth_bytes, int) \
                or max_rss_growth_bytes < 0:
            raise ValueError("max_rss_growth_bytes must be an int >= 0")
        self._loader = loader
        self.slot = ENCODER_SLOTS[slot]
        self._env = env
        self.max_latency_ms = float(max_latency_ms)
        self.max_rss_growth_bytes = max_rss_growth_bytes
        self.low_confidence_threshold = float(low_confidence_threshold)
        self._candidate = None
        self._load_failed = False
        self.telemetry = EscalationTelemetry()

    def _ensure_candidate(self):
        if self._candidate is None and not self._load_failed:
            if self._loader is None:
                self._load_failed = True
                self.telemetry.errors += 1
                return None
            self.telemetry.loader_calls += 1
            try:
                candidate = self._loader()
                if not callable(candidate):
                    raise TypeError("loader must return callable")
                self._candidate = candidate
            except Exception:
                self._load_failed = True
                self.telemetry.errors += 1
        return self._candidate

    def route(
        self,
        query: str,
        baseline_ids: Sequence,
        *,
        abstained: bool = False,
        confidence: Optional[float] = None,
    ) -> EscalationResult:
        baseline = list(baseline_ids)
        tel = self.telemetry
        tel.decisions += 1
        if not escalation_enabled(self._env):
            tel.skipped_disabled += 1
            return EscalationResult(baseline, False, "disabled")
        if not abstained:
            if confidence is None or isinstance(confidence, bool) \
                    or not isinstance(confidence, (int, float)) \
                    or not math.isfinite(confidence) \
                    or not 0.0 <= float(confidence) <= 1.0:
                tel.skipped_no_signal += 1
                return EscalationResult(baseline, False, "no_signal")
            if float(confidence) >= self.low_confidence_threshold:
                tel.skipped_confident += 1
                return EscalationResult(baseline, False, "confident")
        reason = guard_reason(query)
        if reason is not None:
            tel.skipped_guard[reason] = tel.skipped_guard.get(reason, 0) + 1
            return EscalationResult(baseline, False, f"guard:{reason}")
        if not self.slot.available:
            tel.skipped_slot_unavailable += 1
            return EscalationResult(baseline, False, "slot_unavailable")
        candidate = self._ensure_candidate()
        if candidate is None:
            return EscalationResult(baseline, False, "loader_failed")
        rss_before = rss_peak_bytes()
        t0 = time.perf_counter()
        try:
            shadow_ids = list(candidate(query))
        except Exception:
            tel.errors += 1
            return EscalationResult(baseline, False, "candidate_failed")
        finally:
            latency_ms = (time.perf_counter() - t0) * 1000
        rss_after = rss_peak_bytes()
        tel.latency_ms_total += latency_ms
        tel.latency_ms_max = max(tel.latency_ms_max, latency_ms)
        growth = None
        if rss_before is not None and rss_after is not None:
            growth = max(0, rss_after - rss_before)
            tel.rss_peak_bytes_max = max(tel.rss_peak_bytes_max or 0, rss_after)
            tel.rss_growth_bytes_max = max(tel.rss_growth_bytes_max or 0, growth)
        if latency_ms > self.max_latency_ms:
            tel.latency_budget_violations += 1
            return EscalationResult(baseline, False, "latency_budget")
        if growth is not None and growth > self.max_rss_growth_bytes:
            tel.rss_budget_violations += 1
            return EscalationResult(baseline, False, "rss_budget")
        tel.escalations += 1
        tel.overlap_top10_total += len(set(baseline[:10]) & set(shadow_ids[:10]))
        if shadow_ids[:10] != baseline[:10]:
            tel.would_change_top10 += 1
        trigger = "abstained" if abstained else "low_confidence"
        return EscalationResult(baseline, True, trigger, tuple(shadow_ids))
