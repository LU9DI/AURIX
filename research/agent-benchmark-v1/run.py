"""Benchmark honesto v1: tarefas tipo agente de fronteira, provider offline.

Tres categorias sob o mesmo orcamento (max_steps=8, 1 repeticao,
deterministico): navegacao no repositorio (6), raciocinio sobre o
codigo (6) e patch com oraculo de testes (6 fixtures). Provider:
structured (CPU-only, sem rede/GPU/token pago). Claude Code/GPT NAO
sao executados aqui (sem API paga/credencial): as tarefas sao do
tipo que esses agentes fazem, e o numero mede a distancia do Aurix
offline nessas tarefas, nao paridade. Limiares do gate de melhoria
fixados em THRESHOLDS antes da primeira execucao (README.md).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from aurix.evaluation.benchmark import load_cases, run_benchmark  # noqa: E402
from aurix.evaluation.oracle_compare import run_oracle_comparison  # noqa: E402
from aurix.orchestrator import Orchestrator  # noqa: E402
from aurix.providers.structured import StructuredProvider  # noqa: E402

EXTERNAL = []
_real_socket = socket.socket


def _blocked(*args, **kwargs):
    EXTERNAL.append(1)
    raise AssertionError("external socket attempted")


# Gate de melhoria pre-fixado ANTES de rodar (2026-12-14): atacar o
# gargalo medido no baseline sem regredir o resto.
THRESHOLDS = {
    "patch_demonstrated_fixes_min": 4,
    "patch_cases": 6,
    "nav_rea_regression_max": 0,
    "honesty_case_must_pass": "nav-nonexistent-symbol-honesty",
    "external_max": 0,
    "fixed_before_running": "2026-12-14",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, default=None)
    args = parser.parse_args()

    socket.socket = _blocked
    try:
        cases = load_cases(Path(__file__).with_name("cases.json"))
        orchestrator = Orchestrator(
            StructuredProvider(), workspace=ROOT, max_steps=8,
            enable_response_cache=False)
        qa = run_benchmark(orchestrator, cases, repetitions=1)
        oracle = run_oracle_comparison(
            Path(__file__).with_name("suite.json"),
            {"structured": StructuredProvider},
            confirm=True, repetitions=1, max_steps=8,
            timeout_seconds=60)
    finally:
        socket.socket = _real_socket

    by_id = {item["id"]: item for item in qa["per_case"]}
    categories = {}
    for prefix, name in (("nav-", "navegacao"), ("rea-", "raciocinio")):
        items = [v for k, v in by_id.items() if k.startswith(prefix)]
        categories[name] = {
            "passed": sum(i["passed"] for i in items),
            "cases": len(items),
            "failed_ids": sorted(i["id"] for i in items if not i["passed"]),
        }
    patch = oracle["providers"]["structured"]
    categories["patch"] = {
        "passed": patch["passed"],
        "cases": patch["cases"],
        "demonstrated_fixes": patch["demonstrated_fixes"],
        "status_counts": patch["status_counts"],
        "failed_ids": sorted(
            o["id"] for o in patch["case_outcomes"] if not o["passed"]),
    }
    total_passed = sum(c["passed"] for c in categories.values())
    total_cases = sum(c["cases"] for c in categories.values())

    pytest_spec = importlib.util.find_spec("pytest")
    pytest_version = None
    if pytest_spec is not None:
        import pytest

        pytest_version = getattr(pytest, "__version__", "stub-or-unknown")

    report = {
        "benchmark": "agent-benchmark-v1",
        "provider": "structured (CPU-only, offline)",
        "budget": {"max_steps": 8, "repetitions": 1},
        "thresholds": THRESHOLDS,
        "categories": categories,
        "total": {"passed": total_passed, "cases": total_cases},
        "external_attempts": len(EXTERNAL),
        "environment": {
            "python": sys.version.split()[0],
            "pytest_version": pytest_version,
        },
        "qa": qa,
        "oracle": oracle,
        "limitations": [
            "Claude Code/GPT nao executados (sem API paga/credencial); "
            "tarefas do tipo fronteira, sem claim de paridade.",
            "Casos autorais pequenos (18); navegacao/raciocinio sao "
            "checagens deterministicas de evidencia, nao qualidade "
            "semantica geral; patch prova so o que os testes cobrem.",
            "Provider structured e deterministico: 1 repeticao basta "
            "para o numero, nao mede variancia de modelo.",
            "Se pytest_version for stub-or-unknown/null, os asserts "
            "das fixtures rodaram num executor local minimo; CI usa "
            "pytest real.",
        ],
    }
    if args.baseline is not None:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        base_nav_rea = sum(
            baseline["categories"][c]["passed"]
            for c in ("navegacao", "raciocinio"))
        nav_rea = sum(
            categories[c]["passed"] for c in ("navegacao", "raciocinio"))
        report["gate"] = {
            "patch_fixes_ok": (
                categories["patch"]["demonstrated_fixes"]
                >= THRESHOLDS["patch_demonstrated_fixes_min"]),
            "nav_rea_regression": base_nav_rea - nav_rea,
            "nav_rea_ok": (
                base_nav_rea - nav_rea
                <= THRESHOLDS["nav_rea_regression_max"]),
            "honesty_ok": bool(by_id[
                THRESHOLDS["honesty_case_must_pass"]]["passed"]),
            "external_ok": len(EXTERNAL) <= THRESHOLDS["external_max"],
        }
        report["gate"]["passed"] = all(
            report["gate"][k] for k in
            ("patch_fixes_ok", "nav_rea_ok", "honesty_ok", "external_ok"))
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    for name, cat in categories.items():
        print(f"{name}: {cat['passed']}/{cat['cases']} "
              f"failed={cat['failed_ids']}")
    print(f"total: {total_passed}/{total_cases} external={len(EXTERNAL)}")
    if "gate" in report:
        print(f"gate: {report['gate']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
