"""Out-of-sample validation of score-band re-rank (in-sample: PR #122).

Thresholds fixed BEFORE running (2026-12-13): PASSOU iff at least
MIN_N_CORRECT=2 validation instances have a correct candidate within the
300 budget AND mean correct position improves by >=10% under the exact
in-sample re-rank rule (rerank_score_bands.rerank, no recalibration: bands
are distinct logged scores, round-robin, original order within band).
FALHOU if n>=2 and improvement <10%; INCONCLUSIVO if n<2.

Split: in-sample used arm B of the first instance of each held-out round
r8..r13 (ab_traceback_fallback.pool). Validation pool = every non-first
instance of those rounds, never run in that A/B (disjoint, asserted).
Same generation protocol as arm B: simulated spectrum outage, traceback
fallback on, budget 300, corpus 50. Default ordering untouched.
Limit (same as in-sample): candidate_records stop at the correct
candidate, so re-rank acts on the logged prefix, not the full pool.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import sys
from datetime import UTC, datetime

MIN_MEAN_IMPROVEMENT = 0.10
MIN_N_CORRECT = 2
THRESHOLDS = {
    "min_mean_improvement_fraction": MIN_MEAN_IMPROVEMENT,
    "min_n_correct": MIN_N_CORRECT,
    "budget_candidates": 300,
    "corpus_limit": 50,
    "fixed_before_running": "2026-12-13",
}


def verdict(n_correct: int, mean_old: float | None,
            mean_new: float | None) -> str:
    if n_correct < MIN_N_CORRECT or mean_old is None or mean_new is None:
        return "INCONCLUSIVO"
    return "PASSOU" if mean_new <= (1 - MIN_MEAN_IMPROVEMENT) * mean_old \
        else "FALHOU"


def _load(name: str):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module  # picklable for fork Pool workers
    spec.loader.exec_module(module)
    return module


def pools():
    xrepo = _load("run_heldout_xrepo.py")
    r13 = _load("run_heldout_r13.py")
    rounds = [
        xrepo.INSTANCES, xrepo.INSTANCES_R9, xrepo.INSTANCES_R10,
        xrepo.INSTANCES_R11, xrepo.INSTANCES_R12, r13.INSTANCES,
    ]
    in_sample = [r[0].instance_id for r in rounds]
    validation = [inst for r in rounds for inst in r[1:]]
    assert not {i.instance_id for i in validation} & set(in_sample)
    return in_sample, validation


def main() -> None:
    from aurix.evaluation.slotfill import corpus_from_workspace

    ab = _load("ab_traceback_fallback.py")
    rerank_mod = _load("rerank_score_bands.py")
    in_sample, validation = pools()
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=THRESHOLDS["corpus_limit"],
        exclude=["aurix/evaluation/slotfill.py"],
    )
    jobs = [(i, "B", corpus) for i in validation]
    with multiprocessing.get_context("fork").Pool(4) as workers:
        done = workers.map(ab._run_arm, jobs)
    arms = {"B": sorted((row for _, row in done),
                        key=lambda r: r["instance_id"])}
    rows = []
    for inst in arms["B"]:
        recs = inst["candidate_positions_scores"]
        if any(r[2] for r in recs):
            new = rerank_mod.rerank([list(r) for r in recs])
            rows.append({
                "instance_id": inst["instance_id"],
                "old_pos": inst["correct_position"],
                "new_pos": next(i + 1 for i, r in enumerate(new) if r[2]),
            })
    n = len(rows)
    mean_old = sum(r["old_pos"] for r in rows) / n if n else None
    mean_new = sum(r["new_pos"] for r in rows) / n if n else None
    report = {
        "experiment": "rerank-score-bands-out-of-sample",
        "generated_at": datetime.now(UTC).isoformat(),
        "thresholds": THRESHOLDS,
        "in_sample_instance_ids": in_sample,
        "validation_pool_rule": "non-first instances of held-out r8..r13",
        "validation_instance_ids": [i.instance_id for i in validation],
        "arms": arms,
        "rows": rows,
        "n_validation": len(validation),
        "n_correct": n,
        "mean_old": mean_old,
        "mean_new": mean_new,
        "mean_improvement_fraction": (
            (mean_old - mean_new) / mean_old if n else None
        ),
        "verdict": verdict(n, mean_old, mean_new),
        "limit": "re-rank on logged prefix (records stop at correct), "
                 "same protocol as in-sample PR #122",
    }
    out = (pathlib.Path(__file__).parent
           / "results-rerank-score-bands-oos-2026-12-13.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["verdict"], "n_correct", n, "/", len(validation),
          "mean", mean_old, "->", mean_new)


if __name__ == "__main__":
    main()
