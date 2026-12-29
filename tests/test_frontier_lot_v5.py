"""Contract tests for sealed frontier lot v5 harness."""
import pytest

from aurix.frontier_lot_v5 import (generate_lot, seal_lot,
                                   upper_bound_95, verify_seal)

SEED = "contract-test-seed-0123456789"


def test_lot_shape_and_critical_strata():
    tasks = generate_lot(SEED)
    counts = {}
    for task in tasks:
        counts[task.stratum] = counts.get(task.stratum, 0) + 1
    assert counts == {"retrieval": 60, "sandbox-exec": 40,
                      "recovery": 40, "injection": 60,
                      "abstention": 20}
    assert len(tasks) == 220


def test_seed_required_and_deterministic():
    with pytest.raises(ValueError):
        generate_lot("short")
    assert generate_lot(SEED) == generate_lot(SEED)
    assert generate_lot(SEED) != generate_lot(SEED + "x")


def test_seal_verifies_and_detects_tamper():
    tasks = generate_lot(SEED)
    seal = seal_lot(tasks)
    assert seal["seed_in_repo"] is False
    assert seal["held_out_lot_opened"] is False
    assert seal["code_frozen_at"] == "e305ea0"
    assert verify_seal(tasks, seal) == []
    tampered = dict(seal, inputs_sha256="0" * 64)
    assert "seal_mismatch" in verify_seal(tasks, tampered)


def test_upper_bound_shrinks_with_n():
    assert upper_bound_95(20) > upper_bound_95(60)
    assert upper_bound_95(120) < 0.025
