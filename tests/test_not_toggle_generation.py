"""Not-toggle family: unary not insert/remove, opt-in late slot only."""
from aurix.evaluation.slotfill import (
    _not_toggle_candidates,
    propose_slotfill_repair,
)
from aurix.evaluation.ige01 import SkillInstance


def test_insert_and_remove():
    assert _not_toggle_candidates("if ready:") == ["if not (ready):"]
    assert _not_toggle_candidates("if not ready:") == ["if ready:"]
    assert _not_toggle_candidates("return x > 0") == ["return not (x > 0)"]
    assert _not_toggle_candidates("return not done") == ["return done"]


def test_strings_untouched():
    assert _not_toggle_candidates('x = "not y"') == ['x = not ("not y")']


def _instance():
    return SkillInstance(
        instance_id="not-toggle-smoke", module_name="candidate",
        source="def blocked(name, allowed):\n    return name in allowed\n",
        test_source="from candidate import blocked\n"
                    "def test_b():\n"
                    "    assert blocked('a', {'a'}) is False\n"
                    "    assert blocked('b', {'a'}) is True\n",
    )


def test_opt_in_late_slot_default_off():
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(
        _instance(), corpus, confirm=True, max_candidates=50,
        experimental_not_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "not_toggle_edit"
    assert on["not_toggle_candidates_tried"] >= 1
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "not_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                  max_candidates=50)
    assert off["not_toggle_candidates_tried"] == 0
    assert all(c["kind"] != "not_toggle_edit"
               for c in off["candidate_records"])
