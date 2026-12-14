"""Transposition family: arg/operand swaps, commutative/starred, opt-in."""
from aurix.evaluation.slotfill import (
    _transposition_candidates,
    propose_slotfill_repair,
)
from aurix.evaluation.ige01 import SkillInstance


def test_swaps_args_and_noncommutative_operands():
    got = _transposition_candidates("return combine(alpha, beta, gamma)")
    assert "return combine(beta, alpha, gamma)" in got
    assert "return combine(alpha, gamma, beta)" in got
    assert _transposition_candidates("return total - used") == [
        "return used - total"]
    assert "return b / a" in _transposition_candidates("return a / b")


def test_commutative_starred_and_strings_untouched():
    assert _transposition_candidates("return a + b") == []
    assert _transposition_candidates("return a * b") == []
    assert _transposition_candidates("return f(*args, other)") == []
    assert _transposition_candidates("return 'a - b'") == []
    assert _transposition_candidates("return f(x, x)") == []


def _instance():
    return SkillInstance(
        instance_id="transposition-smoke", module_name="candidate",
        source="def remaining(total, used):\n    return used - total\n",
        test_source="from candidate import remaining\n"
                    "def test_remaining():\n"
                    "    assert remaining(10, 3) == 7\n",
    )


def test_opt_in_generates_transposition_repair_default_off():
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                 max_candidates=50,
                                 experimental_transposition=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "transposition_edit"
    assert "total - used" in on["proposal"]
    assert on["transposition_candidates_tried"] >= 1
    off = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                  max_candidates=50)
    assert off["experimental_transposition"] is False
    assert off["transposition_candidates_tried"] == 0
    assert all(r["kind"] != "transposition_edit"
               for r in off["candidate_records"])
