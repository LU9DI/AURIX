"""Preset batch25: batch aprovado nomeado, fail-closed, default intacto."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import propose_slotfill_repair

INST = SkillInstance(
    instance_id="preset-batch25-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n"
                "def test_b():\n    assert f(2, 2) == 4\n")
CORPUS = ["def g(a, b):\n    return a + b\n"]


def test_preset_equals_explicit_flags():
    preset = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_preset="batch25")
    explicit = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_oracle_batch=True,
        oracle_batch_size=25)
    for key in ("status", "candidates_tried", "oracle_subprocess_launches",
                "oracle_test_executions"):
        assert preset[key] == explicit[key]
    assert [c["rendered"] for c in preset["candidate_records"]] == \
        [c["rendered"] for c in explicit["candidate_records"]]
    assert preset["experimental_preset"] == "batch25"
    assert explicit["experimental_preset"] is None
    assert preset["status"] == "verified_proposal"


def test_preset_fail_closed():
    with pytest.raises(ValueError, match="unknown experimental_preset"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_preset="turbo")
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_preset="batch25",
            experimental_strip_toggle_late_slot=True)
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_preset="batch25", oracle_batch_size=50)
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_preset="batch25",
            experimental_kind_rr_head10=True)


def test_default_has_no_preset():
    r = propose_slotfill_repair(INST, CORPUS, confirm=True, max_candidates=50)
    assert r["experimental_preset"] is None
    assert r["status"] == "verified_proposal"
