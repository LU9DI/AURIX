"""Sorted-toggle family: canonical-order toggle, opt-in late slot only."""
from aurix.evaluation.slotfill import _sorted_toggle_candidates, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def test_wrap_unwrap_and_untouched():
    assert _sorted_toggle_candidates("return xs") == ["return sorted(xs)"]
    assert _sorted_toggle_candidates("return sorted(xs)") == ["return xs"]
    assert _sorted_toggle_candidates("x = sorted(ys, reverse=True)") == []
    assert _sorted_toggle_candidates("return a < b") == []
    assert _sorted_toggle_candidates('x = "sorted(xs)"') == []


def test_opt_in_late_slot_default_off():
    src = ("def canon(xs):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return xs\n")
    inst = SkillInstance(
        instance_id="sorted-toggle-smoke", module_name="candidate", source=src,
        test_source="from candidate import canon\n"
                    "def test_c():\n"
                    "    assert canon([3, 1, 2]) == [1, 2, 3]\n"
                    "    assert canon([2, 3, 1]) == [1, 2, 3]\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_sorted_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "sorted_toggle_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "sorted_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["sorted_toggle_candidates_tried"] == 0
    assert all(c["kind"] != "sorted_toggle_edit" for c in off["candidate_records"])
