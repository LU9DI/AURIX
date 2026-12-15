"""Benchmark v2: v1 (nav6/rea6/patch6) + raciocinio novo (8+honestidade)
+ gates diferenciais transitar/falar-IAs. Limiares em THRESHOLDS fixados
ANTES da melhoria (README.md). Claude/GPT nao executados; sem claim."""

from __future__ import annotations
import argparse
import json
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V1 = ROOT / "research/agent-benchmark-v1"
sys.path.insert(0, str(ROOT))
from aurix.evaluation.benchmark import load_cases, run_benchmark  # noqa: E402
from aurix.evaluation.oracle_compare import run_oracle_comparison  # noqa: E402
from aurix.orchestrator import Orchestrator  # noqa: E402
from aurix.providers.structured import StructuredProvider  # noqa: E402

EXTERNAL = []
_real = socket.socket


def _blocked(*a, **k):
    EXTERNAL.append(1)
    raise AssertionError("external socket attempted")


THRESHOLDS = {
    "rea_v1_min": 4,
    "rea_v1_cases": 6,
    "rea_new_min": 5,
    "rea_new_cases": 8,
    "nav_min": 6,
    "patch_fixes_min": 4,
    "honesty_must_pass": ["nav-nonexistent-symbol-honesty", "rea2-nonexistent-honesty"],
    "external_max": 0,
    "differential_gates_must_pass": ["embedded_surface_e2e.py", "agent_protocol_e2e.py"],
    "fixed_before_running": "2026-12-14",
}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--skip-gates", action="store_true")
    args = p.parse_args()
    socket.socket = _blocked
    try:
        cases = load_cases(V1 / "cases.json") + load_cases(
            Path(__file__).with_name("cases-new.json")
        )
        qa = run_benchmark(
            Orchestrator(
                StructuredProvider(), workspace=ROOT, max_steps=8, enable_response_cache=False
            ),
            cases,
            repetitions=1,
        )
        oracle = run_oracle_comparison(
            V1 / "suite.json",
            {"structured": StructuredProvider},
            confirm=True,
            repetitions=1,
            max_steps=8,
            timeout_seconds=60,
        )
    finally:
        socket.socket = _real
    by = {i["id"]: i for i in qa["per_case"]}

    def cat(prefix, exclude=()):
        items = [v for k, v in by.items() if k.startswith(prefix) and k not in exclude]
        return {
            "passed": sum(i["passed"] for i in items),
            "cases": len(items),
            "failed_ids": sorted(i["id"] for i in items if not i["passed"]),
        }

    cats = {
        "navegacao": cat("nav-"),
        "raciocinio_v1": cat("rea-"),
        "raciocinio_novo": cat("rea2-", ("rea2-nonexistent-honesty",)),
    }
    patch = oracle["providers"]["structured"]
    cats["patch"] = {
        "passed": patch["passed"],
        "cases": patch["cases"],
        "demonstrated_fixes": patch["demonstrated_fixes"],
        "failed_ids": sorted(o["id"] for o in patch["case_outcomes"] if not o["passed"]),
    }
    gates = {}
    if not args.skip_gates:
        for name in THRESHOLDS["differential_gates_must_pass"]:
            r = subprocess.run(
                [sys.executable, str(ROOT / "research" / name)],
                capture_output=True,
                text=True,
                timeout=120,
            )
            gates[name] = {
                "exit": r.returncode,
                "passed": r.returncode == 0,
                "tail": (r.stdout + r.stderr)[-500:],
            }
    gate = {
        "rea_v1_ok": cats["raciocinio_v1"]["passed"] >= 4,
        "rea_new_ok": cats["raciocinio_novo"]["passed"] >= 5,
        "nav_ok": cats["navegacao"]["passed"] >= 6,
        "patch_ok": cats["patch"]["demonstrated_fixes"] >= 4,
        "honesty_ok": all(by[i]["passed"] for i in THRESHOLDS["honesty_must_pass"]),
        "external_ok": len(EXTERNAL) == 0,
        "gates_ok": bool(gates) and all(g["passed"] for g in gates.values()),
    }
    gate["passed"] = all(gate.values())
    report = {
        "benchmark": "agent-benchmark-v2",
        "thresholds": THRESHOLDS,
        "categories": cats,
        "external_attempts": len(EXTERNAL),
        "differential_gates": gates,
        "gate": gate,
        "qa": qa,
        "oracle": oracle,
        "limitations": [
            "Claude/GPT nao executados; sem claim de paridade.",
            "must_contain deterministico, nao qualidade semantica geral.",
            "cases contem simbolos: research penalizado no ranking.",
        ],
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for n, c in cats.items():
        print(f"{n}: {c['passed']}/{c['cases']} failed={c['failed_ids']}")
    print(
        f"external={len(EXTERNAL)} gates={ {k: v['passed'] for k, v in gates.items()} } gate={gate}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
