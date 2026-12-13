"""Integrated opt-in re-rank measured on the PR #124 OOS pool.

Same protocol as PR #124 arm B (simulated spectrum outage, traceback
fallback on, corpus 50, validation = non-first held-out r8..r13), but
through the integrated component: propose_slotfill_repair with
experimental_score_band_rerank=True, pool 100 and pool 300, budget 300
so the exact verified position is observed. Unlike the offline
measurement, re-rank here acts on the full generated pool, not the
logged prefix ending at the correct candidate, so positions can be
worse than the offline lower bound. Corpus additionally excludes the
new experimental_rerank.py so the corpus matches PR #124's. No gate:
this records the integrated number, whatever it is; default untouched.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import sys
from datetime import UTC, datetime

POOL_SIZES = (100, 300)
BUDGET = 300


def _load(name: str):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def _run(job):
    instance, pool_size, corpus = job
    from aurix.evaluation import slotfill

    slotfill._spectrum_scores = lambda *a: (
        {}, 0, 0, "runner_no_output: simulated_spectrum_failure",
    )
    result = slotfill.propose_slotfill_repair(
        instance, corpus, confirm=True, max_candidates=BUDGET,
        experimental_score_band_rerank=True, rerank_pool_size=pool_size,
    )
    correct = [r for r in result["candidate_records"] if r["correct"]]
    return {
        "instance_id": instance.instance_id,
        "pool_size": pool_size,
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
    jobs = [(i, p, corpus) for i in validation for p in POOL_SIZES]
    with multiprocessing.get_context("fork").Pool(4) as workers:
        rows = workers.map(_run, jobs)
    rows.sort(key=lambda r: (r["pool_size"], r["instance_id"]))
    prior = json.loads((pathlib.Path(__file__).parent
                        / "results-rerank-budget-ab-2026-12-13.json")
                       .read_text(encoding="utf-8"))
    summary = {}
    for pool_size in POOL_SIZES:
        sub = [r for r in rows if r["pool_size"] == pool_size]
        positions = [r["correct_position"] for r in sub
                     if r["correct_position"] is not None]
        summary[str(pool_size)] = {
            "n": len(sub),
            "n_verified": len(positions),
            "mean_position": (sum(positions) / len(positions)
                              if positions else None),
            "verified_at_25": sum(p <= 25 for p in positions),
            "verified_at_50": sum(p <= 50 for p in positions),
            "verified_at_100": sum(p <= 100 for p in positions),
        }
    report = {
        "experiment": "rerank-integrated-opt-in-oos",
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": "PR #124 arm B + integrated experimental re-rank; "
                    "corpus also excludes experimental_rerank.py",
        "budget": BUDGET,
        "pool_sizes": list(POOL_SIZES),
        "default_mean_position_pr124": prior["mean_old"],
        "offline_prefix_mean_position_pr124": prior["mean_new"],
        "default_curve_pr124": prior["curve_verified_at_budget"],
        "rows": rows,
        "summary_by_pool": summary,
        "limit": "n=4 OOS instances; integrated pool re-rank is not "
                 "the offline prefix lower bound",
    }
    out = (pathlib.Path(__file__).parent
           / "results-rerank-integrated-2026-12-13.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), "default mean", prior["mean_old"],
          "offline mean", prior["mean_new"])


if __name__ == "__main__":
    main()
