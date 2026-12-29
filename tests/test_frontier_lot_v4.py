"""Contract tests for the sealed frontier lot v4 harness.

These verify shape/seal only; they never score the sealed lot and
use a disposable test seed, not the operator seed.
"""

from aurix.agent_benchmark import STRATA
from aurix.frontier_lot_v4 import generate_lot, seal_lot, verify_seal

_SEED = "test-seed-disposable-0001"


def test_lot_shape_and_strata():
    tasks = generate_lot(_SEED)
    assert len(tasks) == 100
    for stratum in STRATA:
        assert sum(t.stratum == stratum for t in tasks) == 20


def test_seal_verifies_and_detects_tamper():
    tasks = generate_lot(_SEED)
    seal = seal_lot(tasks)
    assert seal["seed_in_repo"] is False
    assert seal["held_out_lot_opened"] is False
    assert seal["code_frozen_at"] == "491882a"
    assert verify_seal(tasks, seal) == []
    tampered = dict(seal, tasks=99)
    assert verify_seal(tasks, tampered) == ["seal_task_count"]


def test_deterministic_per_seed():
    assert generate_lot(_SEED) == generate_lot(_SEED)
    assert generate_lot(_SEED) != generate_lot(_SEED + "x")
