#!/usr/bin/env python3
"""H3 planning/tool-use dev measurement (never gate evidence).

Runs the public planning dev lot through the deterministic planner
(real OS sandbox, bubblewrap fail-closed) and through the previous
combined dev runner as baseline, same tasks, and prints both
manifests plus the pre-registered H3 verdict.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurix.agent_benchmark import run_benchmark, validate_manifest
from aurix.failure_triage import combined_dev_runner
from aurix.planning_tooluse import (
    hypothesis_verdict,
    planning_dev_lot,
    planning_dev_lot_v2,
    planning_runner,
)


def _dirty() -> bool:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True,
            text=True, timeout=10, check=False)
        return bool(out.stdout.strip())
    except Exception:
        return True


def main() -> int:
    tasks = planning_dev_lot(per_stratum=20) + planning_dev_lot_v2(per_stratum=20)
    config = {"hypothesis": "H3-planning-tooluse",
              "fault_injection": "first sandbox call fails on recovery",
              "sandbox": "bubblewrap fail-closed (network+filesystem)"}
    manifest = run_benchmark(
        tasks,
        lambda t: planning_runner(
            t, fault_first_sandbox=t.stratum == "recovery"),
        config=config, dirty=_dirty(), license_spdx="NOASSERTION",
        unseen_tasks=False)
    baseline = run_benchmark(
        tasks, combined_dev_runner, config=config, dirty=_dirty(),
        license_spdx="NOASSERTION", unseen_tasks=False)
    report = {
        "schema": "aurix.planning-tooluse-dev/v1",
        "dev_only": True,
        "gate_evidence": False,
        "held_out_lot_opened": False,
        "sealed_lot_tuned": False,
        "absent_limitation": "declared; not measured here",
        "h3": manifest,
        "baseline_combined_dev_runner": {
            "totals": baseline["totals"], "strata": baseline["strata"]},
        "verdict": hypothesis_verdict(manifest),
        "manifest_blockers": validate_manifest(manifest),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
