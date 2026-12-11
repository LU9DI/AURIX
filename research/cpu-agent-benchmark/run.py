"""Compare CPU-only providers inside the real Orchestrator tool loop.

Both providers get the same cases, workspace (this repository), step budget,
and deterministic acceptance checks from aurix.evaluation.benchmark. No
network, GPU, or paid tokens are used. The n-gram provider was designed for
code completion, not instruction following; running it in the agent loop
measures exactly that mismatch, which is the baseline the structured
provider is meant to close. It is not a comparison against frontier models.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from aurix.evaluation.benchmark import load_cases, run_benchmark
from aurix.orchestrator import Orchestrator
from aurix.providers.ngram import NgramProvider
from aurix.providers.structured import StructuredProvider

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=1)
    args = parser.parse_args()

    cases = load_cases(Path(__file__).with_name("cases.json"))
    providers = {
        "ngram": NgramProvider(root=ROOT),
        "structured": StructuredProvider(),
    }
    report = {
        "workspace": "AURIX repository root",
        "cases": len(cases),
        "repetitions": args.repetitions,
        "providers": {},
        "limitations": [
            "Cases were authored alongside the structured provider and are "
            "lexical-evidence questions; they do not measure code generation, "
            "patch quality, or parity with frontier agents.",
            "The n-gram provider is a completion engine, not an instruct "
            "model; its failure here measures protocol mismatch, not its "
            "completion quality (measured separately by bits-per-byte).",
            "Latency is single-machine wall clock and includes n-gram corpus "
            "construction on its first case.",
        ],
    }
    for name, provider in providers.items():
        orchestrator = Orchestrator(
            provider, workspace=ROOT, max_steps=8, enable_response_cache=False
        )
        result = run_benchmark(orchestrator, cases, repetitions=args.repetitions)
        report["providers"][name] = result
        print(
            f"{name}: {result['passed']}/{result['executions']} passed "
            f"(pass_rate={result['pass_rate']}, "
            f"latency_median_ms={result['latency_median_ms']})"
        )
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
