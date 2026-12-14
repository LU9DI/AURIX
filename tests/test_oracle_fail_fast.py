"""Oracle fail-fast: equivalent verdict, fewer test executions, opt-in."""
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _run_oracle_counted, propose_slotfill_repair

INST = SkillInstance(
    instance_id="ff-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n"
                "def test_b():\n    assert f(2, 2) == 4\n"
                "def test_c():\n    assert f(3, 2) == 5\n")


def test_fail_fast_stops_at_first_failure_same_verdict():
    full = _run_oracle_counted(INST, INST.source, 30)
    fast = _run_oracle_counted(INST, INST.source, 30, fail_fast=True)
    assert full == (False, 3)
    assert fast == (False, 1)
    fixed = "def f(a, b):\n    return a + b\n"
    assert _run_oracle_counted(INST, fixed, 30, fail_fast=True) == (True, 3)


def test_opt_in_default_off_same_outcome():
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(INST, corpus, confirm=True,
        max_candidates=50, experimental_oracle_fail_fast=True)
    off = propose_slotfill_repair(INST, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
    assert on["candidates_tried"] == off["candidates_tried"]
    assert on["oracle_test_executions"] <= off["oracle_test_executions"]
    assert on["experimental_oracle_fail_fast"] is True
    assert off["experimental_oracle_fail_fast"] is False
