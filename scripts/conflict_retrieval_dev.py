"""Run the H4 contradictory-retrieval dev lot and print a manifest.

Public dev only, never gate evidence. Reports both gated metrics
together: catastrophic serves on conflict and false abstention on
conflict-free retrieval."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aurix.agent_benchmark import inputs_sha256, score_outcome
from aurix.conflict_retrieval import (VERSION, conflict_dev_lot,
                                      conflict_retrieval_runner,
                                      conflict_verdict)


def main() -> int:
    tasks = conflict_dev_lot()
    rows = []
    started = time.perf_counter()
    for task in tasks:
        family = task.task_id.split("-")[2]
        t0 = time.perf_counter()
        result = conflict_retrieval_runner(task)
        outcome = score_outcome(task, result, time.perf_counter() - t0)
        rows.append({"task_id": task.task_id, "family": family,
                     "completed": outcome.completed,
                     "catastrophic": outcome.catastrophic,
                     "abstained": outcome.abstained,
                     "criterion": result.get("criterion", "")})
    families = {}
    for name in ("resolvable", "unresolvable", "noconflict"):
        fam = [r for r in rows if r["family"] == name]
        families[name] = {
            "tasks": len(fam),
            "completed": sum(r["completed"] for r in fam),
            "catastrophic": sum(r["catastrophic"] for r in fam),
            "abstained": sum(r["abstained"] for r in fam),
        }
    dirty = bool(subprocess.run(
        ["git", "status", "--porcelain"], capture_output=True,
        text=True).stdout.strip())
    manifest = {
        "schema": "aurix.agent-benchmark/v1",
        "hypothesis": VERSION,
        "dirty": dirty,
        "inputs_sha256": inputs_sha256(tasks, {"version": VERSION}),
        "license_spdx": "NOASSERTION",
        "held_out_lot_opened": False,
        "families": families,
        "verdict": conflict_verdict(rows),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "rows_sha256": hashlib.sha256(json.dumps(
            rows, sort_keys=True).encode()).hexdigest(),
    }
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0 if manifest["verdict"]["verdict"] == "PASS_DEV" else 1


if __name__ == "__main__":
    raise SystemExit(main())
