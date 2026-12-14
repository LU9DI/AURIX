"""Strip-toggle family: whitespace-normalisation toggle, opt-in late slot."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _strip_toggle_candidates, propose_slotfill_repair


def test_insert_remove_and_non_text_untouched():
    assert _strip_toggle_candidates("return s") == ["return s.strip()"]
    assert _strip_toggle_candidates("return s.strip()") == ["return s"]
    assert _strip_toggle_candidates("x = s.strip().lower()") == ["x = s.lower()"]
    assert _strip_toggle_candidates("return s.lower()") == ["return s.lower().strip()"]
    assert _strip_toggle_candidates("return a + b") == []
    assert _strip_toggle_candidates("return a < b") == []
    assert _strip_toggle_candidates("return 3") == []


def test_opt_in_late_slot_default_off_and_fail_closed():
    src = ("def clean(s):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return s\n")
    inst = SkillInstance(
        instance_id="strip-toggle-smoke", module_name="candidate", source=src,
        test_source="from candidate import clean\n"
                    "def test_d():\n"
                    "    assert clean('  a ') == 'a'\n"
                    "    assert clean('b') == 'b'\n"
                    "    assert clean(' c d ') == 'c d'\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_strip_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "strip_toggle_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "strip_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["strip_toggle_candidates_tried"] == 0
    assert off["experimental_strip_toggle_late_slot"] is False
    assert all(c["kind"] != "strip_toggle_edit" for c in off["candidate_records"])
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(
            inst, corpus, confirm=True,
            experimental_preset="head10_batch25",
            experimental_strip_toggle_late_slot=True)
    with pytest.raises(ValueError, match="late-slot"):
        propose_slotfill_repair(
            inst, corpus, confirm=True, experimental_oracle_batch=True,
            experimental_strip_toggle_late_slot=True)
