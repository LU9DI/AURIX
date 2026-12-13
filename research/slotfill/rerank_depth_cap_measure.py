"""Depth-capped score-band re-rank, integrated, same OOS pool as PR #125.

Thresholds fixed BEFORE running (2026-12-13): PASSOU iff pool 100,
depth_cap=2, budget 300, same protocol/corpus as
rerank_integrated_measure.py (simulated spectrum outage, traceback
fallback, corpus 50 excluding slotfill.py + experimental_rerank.py,
validation = non-first held-out r8..r13, n=4) gives ALL of:
verified@25 >= 2 (keep uncapped gain vs default 0), verified@50 >= 3
(match default; uncapped integrated was 2), mean correct position
< 43.0 (default; uncapped integrated pool100 was 46.75), 4/4
verified@100. Any miss = FALHOU. No recalibration after seeing rows:
depth_cap=2 was chosen a priori (probe + follow-up per band).
Default ordering untouched; component stays opt-in either way.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import sys
from datetime import UTC, datetime

POOL_SIZE = 100
DEPTH_CAP = 2
BUDGET = 300
THRESHOLDS = {
    "min_verified_at_25": 2,
    "min_verified_at_50": 3,
    "mean_position_below": 43.0,
    "min_verified_at_100": 4,
    "pool_size": POOL_SIZE,
    "depth_cap": DEPTH_CAP,
    "budget": BUDGET,
    "fixed_before_running": "2026-12-13",
}


def verdict(summary: dict) -> str:
    ok = (
        summary["verified_at_25"] >= THRESHOLDS["min_verified_at_25"]
        and summary["verified_at_50"] >= THRESHOLDS["min_verified_at_50"]
        and summary["mean_position"] is not None
        and summary["mean_position"] < THRESHOLDS["mean_position_below"]
        and summary["verified_at_100"] >= THRESHOLDS["min_verified_at_100"]
    )
    return "PASSOU" if ok else "FALHOU"


def _load(name: str):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def _run(job):
    instance, corpus = job
    from aurix.evaluation import slotfill

    slotfill._spectrum_scores = lambda *a: (
        {}, 0, 0, "runner_no_output: simulated_spectrum_failure",
    )
    result = slotfill.propose_slotfill_repair(
        instance, corpus, confirm=True, max_candidates=BUDGET,
        experimental_score_band_rerank=True, rerank_pool_size=POOL_SIZE,
        rerank_depth_cap=DEPTH_CAP,
    )
    correct = [r for r in result["candidate_records"] if r["correct"]]
    return {
        "instance_id": instance.instance_id,
        "pool_generated": result["rerank_pool_generated"],
        "status": result["status"],
        "correct_position": correct[0]["order"] if correct else None,
    }


def main() -> None:
    from aurix.evaluation.slotfill import corpus_from_workspace

    oos = _load("rerank_score_bands_oos.py")
    _, validation = oos.pools()
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50,
        exclude=["aurix/evaluation/slotfill.py",
                 "aurix/evaluation/experimental_rerank.py"],
    )
    jobs = [(i, corpus) for i in validation]
    with multiprocessing.get_context("fork").Pool(4) as workers:
        rows = workers.map(_run, jobs)
    rows.sort(key=lambda r: r["instance_id"])
    positions = [r["correct_position"] for r in rows
                 if r["correct_position"] is not None]
    summary = {
        "n": len(rows),
        "n_verified": len(positions),
        "mean_position": (sum(positions) / len(positions)
                          if positions else None),
        "verified_at_25": sum(p <= 25 for p in positions),
        "verified_at_50": sum(p <= 50 for p in positions),
        "verified_at_100": sum(p <= 100 for p in positions),
    }
    report = {
        "experiment": "rerank-depth-cap-integrated-oos",
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": "PR #125 integrated protocol, pool 100, depth_cap=2",
        "thresholds": THRESHOLDS,
        "baselines": {
            "default_mean_position": 43.0,
            "default_verified_at_25_50_100": [0, 3, 4],
            "uncapped_pool100_mean_position": 46.75,
            "uncapped_pool100_verified_at_25_50_100": [2, 2, 4],
        },
        "rows": rows,
        "summary": summary,
        "verdict": verdict(summary),
        "limit": "n=4 OOS instances, same pool as PR #124/#125; "
                 "not a general improvement claim",
    }
    out = (pathlib.Path(__file__).parent
           / "results-rerank-depth-cap-2026-12-13.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), report["verdict"],
          [r["correct_position"] for r in rows])


if __name__ == "__main__":
    main()
