"""Ranking depths on a held-out pool: history defects, depth never measured.

Thresholds fixed BEFORE running (2026-12-13, committed before execution):
primary arm is the already-approved depth_cap=2 (PR #126, chosen a priori,
measured only on the cross-repo OOS pool n=4). This pool is the 24 real
history defects (run_history.INSTANCES): held-out w.r.t. every re-rank /
depth decision (never run under any depth), NOT held-out w.r.t. generator
calibration (disclosed in run_history). Protocol: run_history corpus 50
per instance (slotfill.py + experimental_rerank.py + target file(s)
excluded), real spectrum (no simulated outage), pool 100, budget 300,
continuation after the re-ranked pool in default order (so a correct
candidate beyond the pool keeps its default position; unverified is
censored at 301). Exact pool labels: one default-order pass labels the
first 100 candidates (oracle verdict suppressed inside the pool so the
pass does not stop early), then continues honestly to budget 300; every
depth arm is the exact permutation of that same labeled pool.

Gate (primary, depth_cap=2 vs default, n=24): PASSOU iff ALL of
capped-mean position (censor 301) strictly below default,
verified@25 >= default, verified@100 >= default. Any miss = FALHOU,
recorded as-is; component stays opt-in either way, default untouched.
depth_cap 1/3 and uncapped (0) are exploratory rows only: no winner
selection from this pool (that would need a fresh held-out pool).
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import sys
from datetime import UTC, datetime

POOL_SIZE = 100
BUDGET = 300
CENSORED = BUDGET + 1
PRIMARY_DEPTH = 2
EXPLORATORY_DEPTHS = (1, 3, 0)
THRESHOLDS = {
    "primary_depth_cap": PRIMARY_DEPTH,
    "pool_size": POOL_SIZE,
    "budget": BUDGET,
    "censored_position": CENSORED,
    "gate": "depth2 capped-mean < default AND verified@25 >= default "
            "AND verified@100 >= default",
    "fixed_before_running": "2026-12-13",
}


def arm_position(scores, labels, default_pos, depth_cap):
    """Exact verified position of one depth arm on the labeled pool."""
    from aurix.evaluation.experimental_rerank import score_band_rerank

    order = score_band_rerank(list(range(len(scores))),
                              lambda i: scores[i], depth_cap=depth_cap)
    for pos, idx in enumerate(order, 1):
        if labels[idx]:
            return pos
    if default_pos is not None and default_pos > len(scores):
        return default_pos  # continuation: default order after the pool
    return CENSORED


def summarize(positions):
    n = len(positions)
    return {
        "n": n,
        "capped_mean_position": sum(positions) / n if n else None,
        "verified_at_25": sum(p <= 25 for p in positions),
        "verified_at_50": sum(p <= 50 for p in positions),
        "verified_at_100": sum(p <= 100 for p in positions),
        "verified_at_300": sum(p <= BUDGET for p in positions),
    }


def verdict(default_summary, primary_summary):
    ok = (
        primary_summary["capped_mean_position"]
        < default_summary["capped_mean_position"]
        and primary_summary["verified_at_25"]
        >= default_summary["verified_at_25"]
        and primary_summary["verified_at_100"]
        >= default_summary["verified_at_100"]
    )
    return "PASSOU" if ok else "FALHOU"


def _load(name):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def _run(job):
    instance, excluded = job
    from aurix.evaluation import slotfill
    from aurix.evaluation.slotfill import corpus_from_workspace

    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50,
        exclude=["aurix/evaluation/slotfill.py",
                 "aurix/evaluation/experimental_rerank.py", *excluded],
    )
    labels = []
    original = slotfill._run_oracle

    def labeling_oracle(inst, source, timeout_seconds):
        correct = original(inst, source, timeout_seconds)
        labels.append(correct)
        # Suppress verdicts inside the pool so all 100 get labeled;
        # after the pool the pass is the honest default search.
        return correct if len(labels) > POOL_SIZE else False

    slotfill._run_oracle = labeling_oracle
    try:
        result = slotfill.propose_slotfill_repair(
            instance, corpus, confirm=True, max_candidates=BUDGET)
    finally:
        slotfill._run_oracle = original
    records = result["candidate_records"]
    assert len(records) == len(labels) == result["candidates_tried"]
    pool_scores = [r["score"] for r in records[:POOL_SIZE]]
    pool_labels = labels[:POOL_SIZE]
    default_pos = next((i + 1 for i, ok in enumerate(labels) if ok), None)
    row = {
        "instance_id": instance.instance_id,
        "pool_labeled": len(pool_scores),
        "candidates_tried_default_pass": result["candidates_tried"],
        "default_position": default_pos,
        "positions": {
            "default": default_pos if default_pos else CENSORED,
            **{f"depth_{d}": arm_position(pool_scores, pool_labels,
                                          default_pos, d)
               for d in (PRIMARY_DEPTH, *EXPLORATORY_DEPTHS)},
        },
    }
    return row


def main():
    history = _load("run_history.py")
    jobs = [(inst, [t] if isinstance(t, str) else list(t))
            for inst, t in history.INSTANCES]
    with multiprocessing.get_context("fork").Pool(4) as workers:
        rows = workers.map(_run, jobs)
    rows.sort(key=lambda r: r["instance_id"])
    arms = ["default", f"depth_{PRIMARY_DEPTH}",
            *[f"depth_{d}" for d in EXPLORATORY_DEPTHS]]
    summaries = {a: summarize([r["positions"][a] for r in rows])
                 for a in arms}
    report = {
        "experiment": "rerank-depth-heldout-history",
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": "run_history n=24, corpus50, real spectrum, pool100, "
                    "budget300, continuation after pool, exact pool labels",
        "thresholds": THRESHOLDS,
        "rows": rows,
        "summaries": summaries,
        "verdict_primary_depth_2": verdict(summaries["default"],
                                           summaries["depth_2"]),
        "limit": "held-out w.r.t. re-rank/depth only; generator was "
                 "calibrated on parts of this pool (run_history); "
                 "depths 1/3/0 exploratory, no selection from this pool",
    }
    out = (pathlib.Path(__file__).parent
           / "results-rerank-depth-heldout-2026-12-13.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summaries), report["verdict_primary_depth_2"])


if __name__ == "__main__":
    main()
