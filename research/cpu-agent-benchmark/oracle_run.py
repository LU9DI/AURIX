"""Compare providers on test-oracle tasks under one shared budget.

Backlog origin: research/cpu-only-agent/README.md, specified next step 3 —
benchmark of real tasks with a test oracle (not only localization):
structured+retrieval vs. a local model, same tasks and budget.

Unlike run.py (lexical location questions inside this repository), this
runner uses the autonomous benchmark suite: each provider must propose a
patch through the Orchestrator protocol, and fixed pytest runs on disposable
fixture copies decide baseline vs. candidate. The structured provider does
not generate code today, so its expected score is zero; recording that zero
under the same budget as a generation provider is the point of the harness.
A local model joins only when explicitly requested with --ollama-model;
nothing here reaches the network otherwise.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from aurix.evaluation.oracle_compare import run_oracle_comparison
from aurix.providers.ngram import NgramProvider
from aurix.providers.structured import StructuredProvider

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SUITE = ROOT / "benchmarks" / "autonomous-smoke" / "suite.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--suite", type=Path, default=DEFAULT_SUITE)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--timeout-seconds", type=int, default=60)
    parser.add_argument(
        "--ollama-model",
        default=None,
        help="Also evaluate this local Ollama model under the same budget",
    )
    args = parser.parse_args()

    factories = {
        "structured": StructuredProvider,
        "ngram": lambda: NgramProvider(root=ROOT),
    }
    if args.ollama_model:
        from aurix.providers.ollama import OllamaProvider

        model = args.ollama_model
        factories[f"ollama:{model}"] = lambda: OllamaProvider(model=model)

    report = run_oracle_comparison(
        args.suite,
        factories,
        confirm=True,
        repetitions=args.repetitions,
        timeout_seconds=args.timeout_seconds,
        max_steps=args.max_steps,
    )
    report["limitations"] = [
        "Cases are small authored known-defect fixtures, not real-repository "
        "tasks; they do not measure parity with frontier agents.",
        "The structured provider does not generate patches, so zero is its "
        "expected score until a generation stage exists behind the verifier.",
        "The n-gram provider is a completion engine, not an instruct model; "
        "its score measures protocol mismatch, not completion quality.",
        *report["limitations"],
    ]
    for name, provider in report["providers"].items():
        print(
            f"{name}: {provider['passed']}/{provider['executions']} passed, "
            f"{provider['demonstrated_fixes']} demonstrated fixes "
            f"(statuses={provider['status_counts']}, "
            f"run_median_ms={provider['run_duration_median_ms']})"
        )
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
