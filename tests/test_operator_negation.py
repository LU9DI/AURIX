"""Operator-negation generation family: flips, strings, opt-in default off."""
from aurix.evaluation.slotfill import (
    _operator_negation_candidates,
    propose_slotfill_repair,
)
from aurix.evaluation.ige01 import SkillInstance


def test_flips_membership_identity_boolean():
    got = _operator_negation_candidates(
        "if x in y and z is None or w not in v:")
    assert "if x not in y and z is None or w not in v:" in got
    assert "if x in y or z is None or w not in v:" in got
    assert "if x in y and z is not None or w not in v:" in got
    assert "if x in y and z is None or w in v:" in got


def test_strings_untouched_and_is_not_flips_back():
    assert _operator_negation_candidates(
        "return 'a in b' if x is not None else y"
    ) == ["return 'a in b' if x is None else y"]


def _instance():
    return SkillInstance(
        instance_id="negation-smoke", module_name="candidate",
        source="def keep(xs, banned):\n"
               "    return [x for x in xs if x in banned]\n",
        test_source="from candidate import keep\n"
                    "def test_keep():\n"
                    "    assert keep([1, 2, 3], {2}) == [1, 3]\n",
    )


def test_opt_in_generates_negation_repair_default_off():
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                 max_candidates=50,
                                 experimental_operator_negation=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "operator_negation"
    assert "x not in banned" in on["proposal"]
    assert on["operator_negation_candidates_tried"] >= 1
    off = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                  max_candidates=50)
    assert off["experimental_operator_negation"] is False
    assert off["operator_negation_candidates_tried"] == 0
    assert all(r["kind"] != "operator_negation"
               for r in off["candidate_records"])
