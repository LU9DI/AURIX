"""Sign-toggle family: unary-minus toggle, opt-in late slot only."""
from aurix.evaluation.slotfill import _sign_toggle_candidates, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def test_insert_remove_and_non_numeric_untouched():
    assert _sign_toggle_candidates("return a - b") == ["return -(a - b)"]
    assert _sign_toggle_candidates("return -x") == ["return x"]
    assert _sign_toggle_candidates('x = "a"') == []
    assert _sign_toggle_candidates("return a < b") == []


def test_opt_in_late_slot_default_off():
    src = ("def diff(a, b):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return a - b\n")
    inst = SkillInstance(
        instance_id="sign-toggle-smoke", module_name="candidate", source=src,
        test_source="from candidate import diff\n"
                    "def test_d():\n"
                    "    assert diff(1, 2) == 1\n"
                    "    assert diff(5, 3) == -2\n"
                    "    assert diff(4, 4) == 0\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_sign_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "sign_toggle_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "sign_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["sign_toggle_candidates_tried"] == 0
    assert all(c["kind"] != "sign_toggle_edit" for c in off["candidate_records"])
