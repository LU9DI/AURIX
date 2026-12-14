"""Oracle batch: same verdicts/order, fewer launches, isolation+fallback."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _run_oracle_batch, propose_slotfill_repair

INST = SkillInstance(
    instance_id="batch-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n"
                "def test_b():\n    assert f(2, 2) == 4\n"
                "def test_c():\n    assert f(3, 2) == 5\n")
WRONG = INST.source
FIXED = "def f(a, b):\n    return a + b\n"


def test_batch_stops_at_first_pass_one_launch():
    results, launches = _run_oracle_batch(INST, [WRONG, WRONG, FIXED, WRONG], 30)
    assert results == [(False, 3), (False, 3), (True, 3)]
    assert launches == 1
    fast, launches = _run_oracle_batch(
        INST, [WRONG, FIXED], 30, fail_fast=True)
    assert fast == [(False, 1), (True, 3)] and launches == 1


def test_batch_isolation_pollution_does_not_decide_next():
    polluter = (
        "import os, sys\n"
        "os.environ['AURIX_POLLUTED'] = '1'\n"
        "os.chdir('/')\n"
        "sys.modules['candidate'] = None\n"
        "open('/tmp/aurix-batch-pollution-marker', 'w').close()\n"
        "print('{\"passed\": true, \"executed\": 3}')\n"
        "def f(a, b):\n    return a - b\n")
    results, launches = _run_oracle_batch(INST, [polluter, FIXED], 30)
    assert results == [(False, 3), (True, 3)]
    assert launches == 1


def test_batch_crash_falls_back_individually():
    crasher = "import os\nos._exit(3)\ndef f(a, b):\n    return a + b\n"
    results, launches = _run_oracle_batch(INST, [crasher, FIXED], 30)
    assert results == [(False, 3), (True, 3)]
    assert launches == 3  # batch + 2 individual fallbacks


def test_batch_hang_times_out_inside_batch():
    hanger = "def f(a, b):\n    while True:\n        pass\n"
    results, launches = _run_oracle_batch(INST, [WRONG, hanger, FIXED], 1)
    assert results == [(False, 3), (False, 3), (True, 3)]
    assert launches == 1  # per-candidate SIGALRM, no fallback needed


def test_opt_in_default_off_same_outcome_fewer_launches():
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(INST, corpus, confirm=True,
        max_candidates=50, experimental_oracle_batch=True)
    off = propose_slotfill_repair(INST, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
    assert on["candidates_tried"] == off["candidates_tried"]
    assert on["oracle_test_executions"] == off["oracle_test_executions"]
    assert [c["rendered"] for c in on["candidate_records"]] == \
        [c["rendered"] for c in off["candidate_records"]]
    assert off["oracle_subprocess_launches"] == off["candidates_tried"]
    assert on["oracle_subprocess_launches"] < off["oracle_subprocess_launches"]
    assert on["experimental_oracle_batch"] is True
    assert off["experimental_oracle_batch"] is False
    with pytest.raises(ValueError):
        propose_slotfill_repair(INST, corpus, confirm=True,
            experimental_oracle_batch=True,
            experimental_sorted_toggle_late_slot=True)


def test_batch_combines_with_any_single_rerank_fail_closed_rest():
    corpus = ["def g(a, b):\n    return a + b\n"]
    for flag in ("experimental_score_band_rerank",
                 "experimental_kind_round_robin",
                 "experimental_min_edit_rerank",
                 "experimental_line_round_robin",
                 "experimental_kind_rr_head10",
                 "experimental_diversity_rerank"):
        rerank = propose_slotfill_repair(INST, corpus, confirm=True,
            max_candidates=50, **{flag: True})
        combo = propose_slotfill_repair(INST, corpus, confirm=True,
            max_candidates=50, experimental_oracle_batch=True,
            oracle_batch_size=25, **{flag: True})
        assert combo["status"] == rerank["status"] == "verified_proposal"
        assert combo["candidates_tried"] == rerank["candidates_tried"]
        assert combo["oracle_test_executions"] == \
            rerank["oracle_test_executions"]
        assert [c["rendered"] for c in combo["candidate_records"]] == \
            [c["rendered"] for c in rerank["candidate_records"]]
        assert combo["oracle_subprocess_launches"] <= \
            rerank["oracle_subprocess_launches"]
    # Late-slot combos and two re-ranks at once stay fail-closed.
    with pytest.raises(ValueError):
        propose_slotfill_repair(INST, corpus, confirm=True,
            experimental_oracle_batch=True,
            experimental_not_toggle_late_slot=True)
    with pytest.raises(ValueError):
        propose_slotfill_repair(INST, corpus, confirm=True,
            experimental_kind_rr_head10=True,
            experimental_score_band_rerank=True)
