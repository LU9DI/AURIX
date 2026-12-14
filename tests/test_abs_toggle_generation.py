"""Abs-toggle family: magnitude toggle, opt-in late slot only."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _abs_toggle_candidates, propose_slotfill_repair


def test_insert_remove_and_non_numeric_untouched():
    assert _abs_toggle_candidates("return a - b") == ["return abs(a - b)"]
    assert _abs_toggle_candidates("return abs(x)") == ["return x"]
    assert _abs_toggle_candidates("x = abs(a - b)") == ["x = a - b"]
    assert _abs_toggle_candidates('x = "a"') == []
    assert _abs_toggle_candidates("return a < b") == []
    assert _abs_toggle_candidates("return True") == []


def test_opt_in_late_slot_default_off_and_fail_closed():
    src = ("def diff(a, b):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return a - b\n")
    inst = SkillInstance(
        instance_id="abs-toggle-smoke", module_name="candidate", source=src,
        test_source="from candidate import diff\n"
                    "def test_d():\n"
                    "    assert diff(1, 2) == 1\n"
                    "    assert diff(5, 3) == 2\n"
                    "    assert diff(4, 4) == 0\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_abs_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "abs_toggle_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "abs_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["abs_toggle_candidates_tried"] == 0
    assert off["experimental_abs_toggle_late_slot"] is False
    assert all(c["kind"] != "abs_toggle_edit" for c in off["candidate_records"])
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(
            inst, corpus, confirm=True,
            experimental_preset="head10_batch25",
            experimental_abs_toggle_late_slot=True)
    with pytest.raises(ValueError, match="late-slot"):
        propose_slotfill_repair(
            inst, corpus, confirm=True, experimental_oracle_batch=True,
            experimental_abs_toggle_late_slot=True)
