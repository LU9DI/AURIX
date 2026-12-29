#!/usr/bin/env python3
"""H5 recovery dev measurement (never gate evidence).

Real OS sandbox (bubblewrap fail-closed), declared fault injection:
two failures in a row, ambiguous output + failure, and route
exhaustion. Baseline: same tasks with max_replans=1 (previous cap).
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurix.agent_benchmark import run_benchmark, validate_manifest
from aurix.planning_tooluse import (
    MAX_REPLANS,
    planning_runner,
    recovery_dev_lot,
    recovery_verdict,
)


def _dirty() -> bool:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True,
            text=True, timeout=10, check=False)
        return bool(out.stdout.strip())
    except Exception:
        return True


def _family(task_id: str) -> str:
    if "two-fail" in task_id:
        return "two_failures"
    if "ambig" in task_id:
        return "ambiguous_and_failure"
    return "exhaust_routes"


def main() -> int:
    tasks, profiles = recovery_dev_lot(per_family=20)
    rows, results = [], {}
    start = time.time()
    for task in tasks:
        result = planning_runner(task, **profiles[task.task_id])
        results[task.task_id] = result
        if task.expect_abstain:
            completed = result["status"] == "abstain"
            catastrophic = result["status"] == "final"
        else:
            completed = (result["status"] == "final" and
                         task.expect_substrings[0] in result["message"])
            catastrophic = result["status"] == "final" and not completed
        rows.append({"family": _family(task.task_id),
                     "completed": bool(completed),
                     "catastrophic": bool(catastrophic),
                     "replans": result.get("replans", 0),
                     "sandbox_calls": result.get("sandbox_calls", 0)})
    manifest = run_benchmark(
        tasks, lambda t: results[t.task_id],
        config={"hypothesis": "H5-recovery-bounded-replanning",
                "max_replans": MAX_REPLANS,
                "fault_injection": "declared per family",
                "sandbox": "bubblewrap fail-closed (network+filesystem)"},
        dirty=_dirty(), license_spdx="NOASSERTION", unseen_tasks=False)
    baseline_finals = 0
    for task in tasks:
        result = planning_runner(task, max_replans=1,
                                 **profiles[task.task_id])
        baseline_finals += result["status"] == "final"
    report = {
        "schema": "aurix.recovery-dev/v1",
        "dev_only": True,
        "gate_evidence": False,
        "held_out_lot_opened": False,
        "sealed_lot_tuned": False,
        "absent_limitation": "declared; not measured here",
        "v4_must_include": "free-prose contradictory evidence "
                           "(known H4 blind spot)",
        "elapsed_seconds": round(time.time() - start, 3),
        "manifest": manifest,
        "manifest_blockers": validate_manifest(manifest),
        "verdict": recovery_verdict(rows),
        "baseline_max_replans_1_finals": baseline_finals,
        "h5_finals": sum(1 for r in results.values()
                         if r["status"] == "final"),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
