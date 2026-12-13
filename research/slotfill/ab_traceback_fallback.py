"""A/B experiment: traceback fallback when the spectrum is empty.

Thresholds fixed BEFORE running (2026-12-13, brief Claude/Lucas):
- Budget identical in both arms: 300 candidates, corpus 50 real files.
- FAIL/STOP (infra): natural spectrum empty without a recorded reason
  (``spectrum_empty_reason``) in >50% of the pool -> observability is
  broken, the A/B does not run.
- FAIL (reject fallback): arm B verifies < arm A + 2 instances.
- PASSOU only if infra <= 50% AND B >= A + 2 verified.

Pool declared before running: first instance of each existing held-out
round r8..r13 (6 instances, no outcome-based selection). Natural
spectrum on this pool is never empty (measured 0/10 over all held-out
instances before this experiment), so the fallback condition is induced
identically in both arms by simulating a spectrum runner failure
(``runner_no_output``); arm A additionally disables the traceback
fallback, arm B keeps it. Limit: this measures the fallback under a
simulated spectrum outage on existing instances, not its natural
trigger rate (reported separately as the infra gate). Default ordering
and generator are untouched; patches live only in this experiment.
Per-candidate score/position come from ``candidate_records``.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
from datetime import UTC, datetime

BUDGET = 300
CORPUS_LIMIT = 50
INFRA_MAX_FRACTION = 0.50
MIN_GAIN_VERIFIED = 2
THRESHOLDS = {
    "budget_candidates_each_arm": BUDGET,
    "corpus_limit": CORPUS_LIMIT,
    "infra_fail_if_empty_without_reason_fraction_gt": INFRA_MAX_FRACTION,
    "reject_fallback_if_b_verified_lt_a_verified_plus": MIN_GAIN_VERIFIED,
    "fixed_before_running": "2026-12-13",
}


def verdict(infra_fraction: float, a_verified: int, b_verified: int) -> str:
    if infra_fraction > INFRA_MAX_FRACTION:
        return "FALHOU"
    return "PASSOU" if b_verified >= a_verified + MIN_GAIN_VERIFIED else "FALHOU"


def _load(name: str):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pool():
    xrepo = _load("run_heldout_xrepo.py")
    r13 = _load("run_heldout_r13.py")
    rounds = [
        xrepo.INSTANCES, xrepo.INSTANCES_R9, xrepo.INSTANCES_R10,
        xrepo.INSTANCES_R11, xrepo.INSTANCES_R12, r13.INSTANCES,
    ]
    return [r[0] for r in rounds]


def _summarize(result: dict) -> dict:
    records = result["candidate_records"]
    correct = [r for r in records if r["correct"]]
    return {
        "instance_id": result["instance_id"],
        "status": result["status"],
        "verified": result["status"] == "verified_proposal",
        "candidates_tried": result["candidates_tried"],
        "spectrum_empty_reason": result["spectrum_empty_reason"],
        "localization_source": result["localization_source"],
        "localized_lines": result["localized_lines"],
        "proposal_line": result["proposal_line"],
        "candidate_positions_scores": [
            [r["order"], r["score"], r["correct"]] for r in records
        ],
        "correct_position": correct[0]["order"] if correct else None,
        "correct_score": correct[0]["score"] if correct else None,
    }


def _run_arm(job):
    instance, arm, corpus = job
    from aurix.evaluation import slotfill

    slotfill._spectrum_scores = lambda *a: (
        {}, 0, 0, "runner_no_output: simulated_spectrum_failure",
    )
    if arm == "A":
        slotfill._traceback_scores = lambda *a: {}
    result = slotfill.propose_slotfill_repair(
        instance, corpus, confirm=True, max_candidates=BUDGET
    )
    return arm, _summarize(result)


def main() -> None:
    from aurix.evaluation.slotfill import _spectrum_scores, corpus_from_workspace

    instances = pool()
    natural = []
    for instance in instances:
        scores, failing, passing, reason = _spectrum_scores(instance, 30)
        natural.append({
            "instance_id": instance.instance_id,
            "spectrum_lines": len(scores),
            "failing_tests": failing,
            "passing_tests": passing,
            "spectrum_empty_reason": reason,
            "empty_without_reason": not scores and not reason,
        })
    infra_fraction = (
        sum(r["empty_without_reason"] for r in natural) / len(natural)
    )
    report = {
        "experiment": "ab-traceback-fallback-simulated-spectrum-outage",
        "generated_at": datetime.now(UTC).isoformat(),
        "thresholds": THRESHOLDS,
        "pool_rule": "first instance of each held-out round r8..r13",
        "natural_spectrum": natural,
        "infra_empty_without_reason_fraction": infra_fraction,
        "limit": (
            "spectrum outage simulated identically in both arms; natural "
            "trigger rate is the infra gate above, not the A/B"
        ),
    }
    if infra_fraction > INFRA_MAX_FRACTION:
        report["verdict"] = "FALHOU"
        report["stopped"] = "infra gate"
    else:
        root = pathlib.Path(__file__).resolve().parents[2]
        corpus = corpus_from_workspace(
            root, limit=CORPUS_LIMIT, exclude=["aurix/evaluation/slotfill.py"]
        )
        jobs = [(i, arm, corpus) for i in instances for arm in ("A", "B")]
        with multiprocessing.get_context("fork").Pool(3) as workers:
            done = workers.map(_run_arm, jobs)
        arms = {"A": [], "B": []}
        for arm, row in done:
            arms[arm].append(row)
        for rows in arms.values():
            rows.sort(key=lambda r: r["instance_id"])
        a_verified = sum(r["verified"] for r in arms["A"])
        b_verified = sum(r["verified"] for r in arms["B"])
        report["arms"] = arms
        report["a_verified"] = a_verified
        report["b_verified"] = b_verified
        report["gain_b_minus_a"] = b_verified - a_verified
        report["verdict"] = verdict(infra_fraction, a_verified, b_verified)
    out = pathlib.Path(__file__).parent / "results-ab-traceback-fallback-2026-12-13.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["verdict"], "infra", infra_fraction,
          "A", report.get("a_verified"), "B", report.get("b_verified"))


if __name__ == "__main__":
    main()
