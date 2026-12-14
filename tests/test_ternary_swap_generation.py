"""Ternary-swap family: inverted IfExp branches, opt-in late slot only."""
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _ternary_swap_candidates, propose_slotfill_repair


def test_swap_and_untouched():
    assert _ternary_swap_candidates("return a if c else b") == \
        ["return b if c else a"]
    assert _ternary_swap_candidates("x = f(1) if ok else g(2)") == \
        ["x = g(2) if ok else f(1)"]
    assert _ternary_swap_candidates("return a if c else a") == []
    assert _ternary_swap_candidates("return a + b") == []
    assert _ternary_swap_candidates('x = "a if c else b"') == []


def test_opt_in_late_slot_default_off():
    src = ("def pick(flag):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return 'no' if flag else 'yes'\n")
    inst = SkillInstance(
        instance_id="ternary-swap-smoke", module_name="candidate", source=src,
        test_source="from candidate import pick\n"
                    "def test_p():\n"
                    "    assert pick(True) == 'yes'\n"
                    "    assert pick(False) == 'no'\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_ternary_swap_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "ternary_swap_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "ternary_swap_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["ternary_swap_candidates_tried"] == 0
    assert all(c["kind"] != "ternary_swap_edit" for c in off["candidate_records"])
