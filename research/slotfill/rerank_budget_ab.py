"""A/B budget curve for score-band re-rank on the cross-repo OOS split.

Arm A = default logged order; arm B = exact score-band re-rank rule from
PR #122 (rerank_score_bands.rerank, no recalibration). Pool = the PR #123
out-of-sample validation split (non-first instances of held-out rounds
r8..r13, AEGIS+HPSI), never used in re-rank calibration (in-sample was
the first instance of each round, disjoint, asserted). Generation is
re-run fresh under the same protocol as PR #123 arm B (simulated spectrum
outage, traceback fallback on, budget 300, corpus 50); verified@budget is
then read off the correct-candidate position in each arm's order for
budgets 25/50/100/300, pooled and split by source repo.

Thresholds fixed BEFORE running (2026-12-13, brief): FALHOU if
B <= A + 1 verified at budget 50 or at budget 100, or if the pooled
cross-repo mean-position gain disappears (mean_new >= mean_old).
PASSOU only if B >= A + 2 at both 50 and 100 and mean_new < mean_old.
Default ordering untouched.
Limit (same as PR #122/#123): candidate_records stop at the correct
candidate, so re-rank acts on the logged prefix, not the full generated
pool; B positions are therefore a lower bound (optimistic for B), which
only strengthens a FALHOU verdict under the gates above.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import sys
from datetime import UTC, datetime

BUDGETS = (25, 50, 100, 300)
GATE_BUDGETS = (50, 100)
MIN_GAIN_VERIFIED = 2
THRESHOLDS = {
    "budgets": list(BUDGETS),
    "gate_budgets": list(GATE_BUDGETS),
    "fail_if_b_verified_le_a_verified_plus_1_at_gate_budget": True,
    "fail_if_pooled_mean_gain_disappears": True,
    "generation_budget_candidates": 300,
    "corpus_limit": 50,
    "fixed_before_running": "2026-12-13",
}


def verdict(curve: dict, mean_old: float | None,
            mean_new: float | None) -> str:
    if mean_old is None or mean_new is None or mean_new >= mean_old:
        return "FALHOU"
    for budget in GATE_BUDGETS:
        counts = curve[str(budget)]
        if counts["B"] <= counts["A"] + MIN_GAIN_VERIFIED - 1:
            return "FALHOU"
    return "PASSOU"


def budget_curve(rows: list[dict]) -> dict:
    return {
        str(budget): {
            "A": sum(r["old_pos"] is not None and r["old_pos"] <= budget
                     for r in rows),
            "B": sum(r["new_pos"] is not None and r["new_pos"] <= budget
                     for r in rows),
        }
        for budget in BUDGETS
    }


def _load(name: str):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module  # picklable for fork Pool workers
    spec.loader.exec_module(module)
    return module


def main() -> None:
    from aurix.evaluation.slotfill import corpus_from_workspace

    ab = _load("ab_traceback_fallback.py")
    oos = _load("rerank_score_bands_oos.py")
    rerank_mod = _load("rerank_score_bands.py")
    in_sample, validation = oos.pools()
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
        new_pos = None
        if any(r[2] for r in recs):
            new = rerank_mod.rerank([list(r) for r in recs])
            new_pos = next(i + 1 for i, r in enumerate(new) if r[2])
        rows.append({
            "instance_id": inst["instance_id"],
            "repo": inst["instance_id"].split("-")[0],
            "old_pos": inst["correct_position"],
            "new_pos": new_pos,
        })
    correct = [r for r in rows if r["old_pos"] is not None]
    n = len(correct)
    mean_old = sum(r["old_pos"] for r in correct) / n if n else None
    mean_new = sum(r["new_pos"] for r in correct) / n if n else None
    curve = budget_curve(rows)
    by_repo = {}
    for repo in sorted({r["repo"] for r in rows}):
        sub = [r for r in rows if r["repo"] == repo]
        sub_correct = [r for r in sub if r["old_pos"] is not None]
        by_repo[repo] = {
            "n": len(sub),
            "n_correct": len(sub_correct),
            "mean_old": (sum(r["old_pos"] for r in sub_correct)
                         / len(sub_correct) if sub_correct else None),
            "mean_new": (sum(r["new_pos"] for r in sub_correct)
                         / len(sub_correct) if sub_correct else None),
            "curve": budget_curve(sub),
        }
    report = {
        "experiment": "rerank-score-bands-budget-ab-cross-repo-oos",
        "generated_at": datetime.now(UTC).isoformat(),
        "thresholds": THRESHOLDS,
        "arms_definition": {
            "A": "default logged order",
            "B": "score-band re-rank (PR #122 rule, no recalibration)",
        },
        "calibration_instance_ids": in_sample,
        "validation_pool_rule": "non-first instances of held-out r8..r13 "
                                "(PR #123 OOS split, never calibration)",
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
        "curve_verified_at_budget": curve,
        "by_repo": by_repo,
        "verdict": verdict(curve, mean_old, mean_new),
        "limit": "re-rank on logged prefix (records stop at correct), "
                 "B positions optimistic lower bound; same protocol "
                 "as PR #122/#123",
    }
    out = (pathlib.Path(__file__).parent
           / "results-rerank-budget-ab-2026-12-13.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["verdict"], "curve", curve,
          "mean", mean_old, "->", mean_new, "by_repo",
          {k: (v["mean_old"], v["mean_new"]) for k, v in by_repo.items()})


if __name__ == "__main__":
    main()
