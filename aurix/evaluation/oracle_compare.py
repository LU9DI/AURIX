"""Compare providers on the same test-oracle tasks under the same budget.

Backlog origin: research/cpu-only-agent/README.md, specified next step 3 —
"Benchmark de tarefas reais com oráculo de testes (não só localização):
structured+recuperação vs. modelo local, mesmas tarefas/orçamento" (also
research/cpu-agent-benchmark/README.md, "próximo nível de evidência").

The autonomous benchmark already provides the oracle for one provider: the
provider proposes a patch through the Orchestrator protocol, the patch is
applied only to a disposable copy, and fixed pytest runs decide baseline vs.
candidate. What was missing is the comparison itself: several providers over
the identical suite, step budget, timeout, and isolation, with repetitions
so a single run is not read as a rate. This module is that harness; it adds
no generation capability to any provider. A provider that does not propose
patches (e.g. the structured CPU-only provider today) scores zero here, and
that zero is the measurement, not a harness failure.

Each repetition receives a fresh provider from its factory so per-run state
(search history, exhausted scripted responses, caches) cannot leak between
repetitions or providers.
"""

from __future__ import annotations

import statistics
import time
from collections import Counter
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aurix import __version__
from aurix.evaluation.autonomous import run_autonomous_benchmark
from aurix.providers.base import Provider
from aurix.tools.execution import IsolationMode

_MAX_PROVIDERS = 8
_MAX_REPETITIONS = 10


def run_oracle_comparison(
    suite_path: str | Path,
    provider_factories: Mapping[str, Callable[[], Provider]],
    *,
    confirm: bool = False,
    repetitions: int = 1,
    timeout_seconds: int = 60,
    max_steps: int = 8,
    isolation: IsolationMode = "trusted",
    sandbox_image: str | None = None,
) -> dict[str, Any]:
    """Run every provider over the same oracle suite with the same budget.

    ``provider_factories`` maps a display name to a zero-argument factory;
    it is called once per repetition so each run starts from fresh state.
    The suite, ``max_steps``, ``timeout_seconds``, and isolation are shared
    by construction — there is no per-provider budget knob to skew results.
    """
    if not confirm:
        raise PermissionError(
            "Explicit confirmation is required to run an oracle comparison "
            "because it executes fixture tests and invokes every provider"
        )
    if not provider_factories or len(provider_factories) > _MAX_PROVIDERS:
        raise ValueError(f"Oracle comparison requires 1-{_MAX_PROVIDERS} providers")
    for name, factory in provider_factories.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Provider names must be non-empty strings")
        if not callable(factory):
            raise ValueError(f"Provider {name!r}: factory must be callable")
    if (
        isinstance(repetitions, bool)
        or not isinstance(repetitions, int)
        or not 1 <= repetitions <= _MAX_REPETITIONS
    ):
        raise ValueError(f"repetitions must be an integer between 1 and {_MAX_REPETITIONS}")

    started = time.perf_counter()
    providers: dict[str, Any] = {}
    suite_digests: set[str] = set()
    for name, factory in provider_factories.items():
        runs = [
            run_autonomous_benchmark(
                suite_path,
                factory(),
                confirm=True,
                timeout_seconds=timeout_seconds,
                max_steps=max_steps,
                isolation=isolation,
                sandbox_image=sandbox_image,
            )
            for _ in range(repetitions)
        ]
        suite_digests.update(run["metadata"]["suite_sha256"] for run in runs)
        cases = runs[0]["cases"]
        executions = cases * repetitions
        passed = sum(run["passed"] for run in runs)
        demonstrated = sum(run["demonstrated_fixes"] for run in runs)
        status_counts = Counter(
            result["status"] for run in runs for result in run["results"]
        )
        providers[name] = {
            "provider_class": runs[0]["metadata"]["provider_class"],
            "cases": cases,
            "repetitions": repetitions,
            "executions": executions,
            "passed": passed,
            "failed": executions - passed,
            "pass_rate": round(passed / executions, 4),
            "demonstrated_fixes": demonstrated,
            "demonstrated_fix_rate": round(demonstrated / executions, 4),
            "status_counts": dict(sorted(status_counts.items())),
            "run_duration_median_ms": round(
                statistics.median(run["duration_ms"] for run in runs), 2
            ),
            "case_outcomes": [
                {
                    "id": result["id"],
                    "repetition": repetition,
                    "status": result["status"],
                    "passed": bool(result.get("passed")),
                    "demonstrated_fix": bool(result.get("demonstrated_fix")),
                }
                for repetition, run in enumerate(runs)
                for result in run["results"]
            ],
            "runs": runs,
        }
    if len(suite_digests) != 1:
        raise RuntimeError(
            "Suite digest changed during the comparison; results are not comparable"
        )
    return {
        "schema_version": 1,
        "benchmark": "oracle-comparison-v1",
        "metadata": {
            "created_at": datetime.now(UTC).isoformat(),
            "aurix_version": __version__,
            "python_version": __import__("platform").python_version(),
            "suite_sha256": suite_digests.pop(),
            "budget": {
                "max_steps": max_steps,
                "timeout_seconds": timeout_seconds,
                "repetitions": repetitions,
                "isolation": isolation,
                "sandbox_image": sandbox_image if isolation == "docker" else None,
            },
        },
        "providers": providers,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "limitations": [
            "Same tasks and budget for every provider; compute per step is not "
            "normalized, so latency is reported, not equalized.",
            "A demonstrated fix means the baseline fixture tests failed and the "
            "candidate tests passed; it proves only behavior covered by those tests.",
            "Providers that do not generate patches score zero by design; that "
            "measures generation absence, not retrieval quality.",
            "Trusted execution is not an OS sandbox; use a reviewed local Docker "
            "image for untrusted fixtures or providers.",
            "Small authored suites measure these fixtures only; they do not "
            "establish parity or superiority against frontier agents.",
        ],
    }
