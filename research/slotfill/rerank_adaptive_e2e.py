"""Cycle 2: executable end-to-end flow generator+ranking+held-out eval.

Runs the real integrated path (propose_slotfill_repair, no labeling
trick) on the history pool n=24 at the tight budget 25, both arms:
default ordering vs opt-in adaptive (pool100, depth_cap=2, head_cap=25).
Measures quality (verified@25), cost (oracle calls = candidates_tried)
and latency (wall seconds per instance). Checkpoint/resume per job.

Gate fixed BEFORE running (2026-12-13): PASSOU iff ALL of adaptive
verified@25 >= default, adaptive total oracle calls <= default, and
adaptive median wall/instance <= 1.5x default median. Note cycle 1
exact positions predict @25 4 vs 5, so quality is expected to fail;
this cycle validates integration equivalence + latency/cost honestly,
with no recalibration and no arm switching. Default untouched.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

BUDGET = 25
THRESHOLDS = {"budget": BUDGET, "arms": ["default", "adaptive"],
              "gate": "@25 adaptive>=default AND oracle calls adaptive"
                      "<=default AND median wall adaptive<=1.5x default",
              "fixed_before_running": "2026-12-13"}


def _load(name):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod
    spec.loader.exec_module(mod)
    return mod


def _run(job):
    instance, excluded, arm = job
    from aurix.evaluation.slotfill import (corpus_from_workspace,
                                          propose_slotfill_repair)
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50,
        exclude=["aurix/evaluation/slotfill.py",
                 "aurix/evaluation/experimental_rerank.py", *excluded])
    kw = {} if arm == "default" else {
        "experimental_score_band_rerank": True, "rerank_pool_size": 100,
        "rerank_depth_cap": 2, "rerank_head_cap": 25}
    start = time.perf_counter()
    result = propose_slotfill_repair(instance, corpus, confirm=True,
                                     max_candidates=BUDGET, **kw)
    return {"instance_id": instance.instance_id, "arm": arm,
            "status": result["status"],
            "verified": result["status"] == "verified_proposal",
            "oracle_calls": result["candidates_tried"],
            "wall_seconds": round(time.perf_counter() - start, 3)}


def summarize(rows):
    return {"n": len(rows), "verified_at_25": sum(r["verified"] for r in rows),
            "total_oracle_calls": sum(r["oracle_calls"] for r in rows),
            "median_wall_seconds": statistics.median(
                r["wall_seconds"] for r in rows),
            "total_wall_seconds": round(sum(r["wall_seconds"] for r in rows), 1)}


def main():
    history = _load("run_history.py")
    jobs = [(i, [t] if isinstance(t, str) else list(t), arm)
            for i, t in history.INSTANCES for arm in ("default", "adaptive")]
    ckpt = pathlib.Path(__file__).parent / ".adaptive-e2e-checkpoint.jsonl"
    done = {}
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[(row["instance_id"], row["arm"])] = row
    todo = [j for j in jobs if (j[0].instance_id, j[2]) not in done]
    print(f"resume: {len(done)} done, {len(todo)} todo", flush=True)
    with multiprocessing.get_context("fork").Pool(8) as w, \
            ckpt.open("a", encoding="utf-8") as fh:
        for row in w.imap_unordered(_run, todo):
            done[(row["instance_id"], row["arm"])] = row
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print("done", row["arm"], row["instance_id"], len(done),
                  flush=True)
    rows = sorted(done.values(), key=lambda r: (r["instance_id"], r["arm"]))
    summaries = {a: summarize([r for r in rows if r["arm"] == a])
                 for a in ("default", "adaptive")}
    d, a = summaries["default"], summaries["adaptive"]
    verdict = "PASSOU" if (a["verified_at_25"] >= d["verified_at_25"]
                           and a["total_oracle_calls"]
                           <= d["total_oracle_calls"]
                           and a["median_wall_seconds"]
                           <= 1.5 * d["median_wall_seconds"]) else "FALHOU"
    report = {"experiment": "rerank-adaptive-e2e-budget25",
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": THRESHOLDS, "rows": rows,
              "summaries": summaries, "verdict": verdict,
              "limit": "history pool reused; wall times under shared CPU, "
                       "median ratio only"}
    out = pathlib.Path(__file__).parent / \
        "results-rerank-adaptive-e2e-2026-12-13.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summaries), verdict)


if __name__ == "__main__":
    main()
