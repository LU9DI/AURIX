"""Round-toggle family: rounding toggle, opt-in late slot only."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _round_toggle_candidates, propose_slotfill_repair


def test_insert_remove_and_non_numeric_untouched():
    assert _round_toggle_candidates("return a / b") == ["return round(a / b)"]
    assert _round_toggle_candidates("return round(x)") == ["return x"]
    assert _round_toggle_candidates("x = round(a / b, 2)") == ["x = a / b"]
    assert _round_toggle_candidates('x = "a"') == []
    assert _round_toggle_candidates("return a < b") == []
    assert _round_toggle_candidates("return True") == []


def test_opt_in_late_slot_default_off_and_fail_closed():
    src = ("def avg(a, b):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return a / b\n")
    inst = SkillInstance(
        instance_id="round-toggle-smoke", module_name="candidate", source=src,
        test_source="from candidate import avg\n"
                    "def test_d():\n"
                    "    assert avg(1, 3) == 0\n"
                    "    assert avg(5, 3) == 2\n"
                    "    assert avg(4, 2) == 2\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_round_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "round_toggle_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "round_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["round_toggle_candidates_tried"] == 0
    assert off["experimental_round_toggle_late_slot"] is False
    assert all(c["kind"] != "round_toggle_edit" for c in off["candidate_records"])
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(
            inst, corpus, confirm=True,
            experimental_preset="head10_batch25",
            experimental_round_toggle_late_slot=True)
    with pytest.raises(ValueError, match="late-slot"):
        propose_slotfill_repair(
            inst, corpus, confirm=True, experimental_oracle_batch=True,
            experimental_round_toggle_late_slot=True)
