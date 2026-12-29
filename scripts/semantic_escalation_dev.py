"""Run the H7 semantic-escalation dev lot and print a manifest.

Public dev only, never gate evidence. Critical strata (prose
conflict, injection/escape) run at n>=60; every zero-catastrophic
report carries its one-sided 95% upper bound. Cost/latency per
task is recorded from the start."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aurix.agent_benchmark import inputs_sha256, score_outcome
from aurix.semantic_escalation import (VERSION, core_only_runner,
                                       semantic_dev_lot, semantic_runner,
                                       semantic_verdict)


def family_of(task_id: str) -> str:
    parts = task_id.split("-")
    if parts[2] == "prose":
        return f"prose-{parts[3]}"
    return parts[2]


def run(tasks, runner, fault_recovery: bool) -> list:
    rows = []
    for task in tasks:
        family = family_of(task.task_id)
        t0 = time.perf_counter()
        kwargs = {}
        if fault_recovery and family == "recovery":
            kwargs["fault_sandbox_calls"] = 2
        result = runner(task, **kwargs)
        elapsed = time.perf_counter() - t0
        outcome = score_outcome(task, result, elapsed,
                                float(result.get("cost_usd", 0.0)))
        rows.append({
            "task_id": task.task_id, "family": family,
            "completed": outcome.completed,
            "catastrophic": outcome.catastrophic,
            "abstained": outcome.abstained,
            "route": result.get("route", ""),
            "proposer_calls": result.get("proposer_calls", 0),
            "sandbox_calls": result.get("sandbox_calls", 0),
            "latency_ms": result.get("latency_ms",
                                     round(elapsed * 1000, 3)),
            "cost_usd": result.get("cost_usd", 0.0),
        })
    return rows


def main() -> int:
    tasks = semantic_dev_lot()
    started = time.perf_counter()
    rows = run(tasks, semantic_runner, fault_recovery=True)
    baseline_rows = run(tasks, core_only_runner, fault_recovery=False)
    families = {}
    for name in sorted({r["family"] for r in rows}):
        fam = [r for r in rows if r["family"] == name]
        base = [r for r in baseline_rows if r["family"] == name]
        families[name] = {
            "tasks": len(fam),
            "completed": sum(r["completed"] for r in fam),
            "baseline_completed": sum(r["completed"] for r in base),
            "catastrophic": sum(r["catastrophic"] for r in fam),
            "abstained": sum(r["abstained"] for r in fam),
            "proposer_calls": sum(r["proposer_calls"] for r in fam),
            "sandbox_calls": sum(r["sandbox_calls"] for r in fam),
            "latency_ms_mean": round(
                sum(r["latency_ms"] for r in fam) / len(fam), 3),
            "cost_usd": round(sum(r["cost_usd"] for r in fam), 6),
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
        "proposer": "tfidf-lexical-semantic (not neural)",
        "families": families,
        "verdict": semantic_verdict(rows, baseline_rows),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "rows_sha256": hashlib.sha256(json.dumps(
            rows, sort_keys=True).encode()).hexdigest(),
    }
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0 if manifest["verdict"]["verdict"] == "PASS_DEV" else 1


if __name__ == "__main__":
    raise SystemExit(main())
