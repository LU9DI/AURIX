"""Arithmetic generation family: flips, unary/strings, opt-in default off."""
from aurix.evaluation.slotfill import (
    _arithmetic_candidates,
    propose_slotfill_repair,
)
from aurix.evaluation.ige01 import SkillInstance


def test_flips_binop_and_augassign():
    got = _arithmetic_candidates("total = a + b * c // d % e ** f")
    assert "total = a - b * c // d % e ** f" in got
    assert "total = a + b / c // d % e ** f" in got
    assert "total = a + b * c / d % e ** f" in got
    assert "total = a + b * c // d // e ** f" in got
    assert "total = a + b * c // d % e * f" in got
    assert _arithmetic_candidates("count += step") == ["count -= step"]


def test_unary_and_strings_untouched():
    assert _arithmetic_candidates("return -x + -y") == ["return -x - -y"]
    assert _arithmetic_candidates("return 'a+b'") == []


def _instance():
    return SkillInstance(
        instance_id="arithmetic-smoke", module_name="candidate",
        source="def remaining(total, used):\n    return total + used\n",
        test_source="from candidate import remaining\n"
                    "def test_remaining():\n"
                    "    assert remaining(10, 3) == 7\n",
    )


def test_opt_in_generates_arithmetic_repair_default_off():
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                 max_candidates=50,
                                 experimental_arithmetic=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "arithmetic_edit"
    assert "total - used" in on["proposal"]
    assert on["arithmetic_candidates_tried"] >= 1
    off = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                  max_candidates=50)
    assert off["experimental_arithmetic"] is False
    assert off["arithmetic_candidates_tried"] == 0
    assert all(r["kind"] != "arithmetic_edit"
               for r in off["candidate_records"])
