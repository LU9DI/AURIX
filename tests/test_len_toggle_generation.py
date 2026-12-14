"""Len-toggle family: cardinality toggle, opt-in late slot only."""
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _len_toggle_candidates, propose_slotfill_repair


def test_wrap_unwrap_and_untouched():
    assert _len_toggle_candidates("return xs") == ["return len(xs)"]
    assert _len_toggle_candidates("return len(xs)") == ["return xs"]
    assert _len_toggle_candidates("if len(xs) > 2:") == ["if xs > 2:"]
    assert _len_toggle_candidates("return a < b") == []
    assert _len_toggle_candidates('x = "len(xs)"') == []


def test_opt_in_late_slot_default_off():
    src = ("def size(xs):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return xs\n")
    inst = SkillInstance(
        instance_id="len-toggle-smoke", module_name="candidate", source=src,
        test_source="from candidate import size\n"
                    "def test_s():\n"
                    "    assert size([1, 2, 3]) == 3\n"
                    "    assert size([]) == 0\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_len_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "len_toggle_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "len_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["len_toggle_candidates_tried"] == 0
    assert all(c["kind"] != "len_toggle_edit" for c in off["candidate_records"])
