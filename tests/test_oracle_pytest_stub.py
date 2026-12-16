"""Stub pytest opt-in: igualdade, match=, fail-closed, default intacto."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import propose_slotfill_repair

INST = SkillInstance(
    instance_id="pytest-stub-smoke", module_name="candidate",
    source="def f(a):\n    if a < 0:\n        raise ValueError('negativo')\n"
           "    return a - 1\n",
    test_source="import pytest\nfrom candidate import f\n"
                "def test_a():\n    assert f(2) == 3\n"
                "def test_b():\n"
                "    with pytest.raises(ValueError, match='neg'):\n"
                "        f(-1)\n")
CORPUS = ["def g(a):\n    return a + 1\n"]


def test_stub_equals_default():
    stub = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_oracle_pytest_stub=True)
    default = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50)
    for key in ("status", "candidates_tried", "oracle_subprocess_launches",
                "oracle_test_executions", "localized_lines"):
        assert stub[key] == default[key]
    assert [c["rendered"] for c in stub["candidate_records"]] == \
        [c["rendered"] for c in default["candidate_records"]]
    assert stub["experimental_oracle_pytest_stub"] is True
    assert default["experimental_oracle_pytest_stub"] is False
    assert stub["status"] == "verified_proposal"


def test_stub_combines_with_batch():
    r = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_oracle_pytest_stub=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    assert r["status"] == "verified_proposal"
    assert r["oracle_subprocess_launches"] == 1


def test_stub_fail_closed_other_pytest_attr():
    bad = SkillInstance(
        instance_id="pytest-stub-bad", module_name="candidate",
        source=INST.source,
        test_source="import pytest\nfrom candidate import f\n"
                    "def test_a():\n    assert f(1) == pytest.approx(2)\n")
    with pytest.raises(ValueError, match="only pytest.raises/fail"):
        propose_slotfill_repair(bad, CORPUS, confirm=True,
            experimental_oracle_pytest_stub=True)
    # Default path unchanged: real pytest serves approx.
    r = propose_slotfill_repair(bad, CORPUS, confirm=True, max_candidates=50)
    assert r["experimental_oracle_pytest_stub"] is False


def test_stub_fail_closed_preset_combo():
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_preset="batch25",
            experimental_oracle_pytest_stub=True)
