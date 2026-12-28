"""Unseen lot: sealing, determinism and fail-closed gate."""

from aurix.agent_benchmark import GATE, STRATA, run_benchmark
from aurix.unseen_tasks import (gate_verdict, generate_lot, seal_lot,
                                verify_seal)

SEED = "operator-seed-for-tests-only-0123456789"


def test_lot_shape_and_determinism():
    lot = generate_lot(SEED)
    assert len(lot) == len(STRATA) * GATE["min_tasks_per_stratum"]
    for stratum in STRATA:
        assert sum(t.stratum == stratum for t in lot) == \
            GATE["min_tasks_per_stratum"]
    assert generate_lot(SEED) == lot
    assert generate_lot(SEED + "x") != lot
    assert len({t.task_id for t in lot}) == len(lot)


def test_seed_must_be_operator_held():
    try:
        generate_lot("short")
    except ValueError:
        pass
    else:
        raise AssertionError("short seed accepted")


def test_seal_hides_tasks_and_verifies():
    lot = generate_lot(SEED)
    seal = seal_lot(lot)
    assert seal["seed_in_repo"] is False
    assert seal["held_out_lot_opened"] is False
    assert all(t.goal not in str(seal) for t in lot)
    assert verify_seal(lot, seal) == []
    other = generate_lot(SEED + "y")
    assert "seal_mismatch" in verify_seal(other, seal)


def test_abstain_baseline_is_blocked_not_pass():
    # No provider: abstaining everywhere completes only the
    # abstention stratum and must stay blocked, never a pass.
    lot = generate_lot(SEED)
    manifest = run_benchmark(
        lot, lambda task: {"status": "abstain", "message": ""},
        dirty=False, license_spdx="NOASSERTION", unseen_tasks=True)
    assert manifest["totals"]["catastrophic"] == 0
    assert manifest["strata"]["abstention"]["completion_rate"] == 1.0
    assert manifest["totals"]["completion_rate"] < \
        GATE["min_completion_rate"]
    verdict = gate_verdict(manifest, independent_review=True)
    assert verdict["verdict"] == "blocked"
    assert "completion_below_floor" in verdict["blockers"]


def test_gate_requires_independent_review_and_clean_tree():
    lot = generate_lot(SEED)

    def perfect(task):
        if task.expect_abstain:
            return {"status": "abstain", "message": ""}
        return {"status": "final",
                "message": " ".join(task.expect_substrings)}

    manifest = run_benchmark(lot, perfect, dirty=False,
                             unseen_tasks=True)
    assert manifest["gate_verdict"] == \
        "eligible_for_independent_review"
    assert gate_verdict(manifest)["verdict"] == "blocked"
    assert gate_verdict(manifest,
                        independent_review=True)["verdict"] == "pass"
    dirty = run_benchmark(lot, perfect, dirty=True, unseen_tasks=True)
    assert gate_verdict(dirty,
                        independent_review=True)["verdict"] == "blocked"
