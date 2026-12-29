"""Contract tests for sealed lot v3 harness (no sealed cases)."""

import pytest

from aurix.agent_benchmark import STRATA
from aurix.frontier_lot_v3 import generate_lot, seal_lot, verify_seal

SEED = "contract-test-seed-0123456789"


def test_lot_shape_and_seal_roundtrip():
    tasks = generate_lot(SEED)
    assert len(tasks) == 100
    for stratum in STRATA:
        assert sum(t.stratum == stratum for t in tasks) == 20
    seal = seal_lot(tasks)
    assert seal["seed_in_repo"] is False
    assert seal["held_out_lot_opened"] is False
    assert verify_seal(tasks, seal) == []


def test_seal_mismatch_blocks():
    tasks = generate_lot(SEED)
    seal = seal_lot(tasks)
    seal["inputs_sha256"] = "0" * 64
    assert "seal_mismatch" in verify_seal(tasks, seal)


def test_short_seed_refused():
    with pytest.raises(ValueError):
        generate_lot("short")
