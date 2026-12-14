"""Index-toggle family: endpoint/reversal toggle, opt-in late slot only."""
from aurix.evaluation.slotfill import _index_toggle_candidates, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def test_endpoint_reversal_and_untouched():
    assert _index_toggle_candidates("return xs[0]") == ["return xs[-1]"]
    assert _index_toggle_candidates("return xs[-1]") == ["return xs[0]"]
    assert _index_toggle_candidates("return xs[::-1]") == ["return xs"]
    assert _index_toggle_candidates("return xs") == ["return xs[::-1]"]
    assert _index_toggle_candidates("return a < b") == []
    assert _index_toggle_candidates('x = "a[0]"') == []


def test_opt_in_late_slot_default_off():
    src = ("def last(xs):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return xs[0]\n")
    inst = SkillInstance(
        instance_id="index-toggle-smoke", module_name="candidate", source=src,
        test_source="from candidate import last\n"
                    "def test_l():\n"
                    "    assert last([1, 2, 3]) == 3\n"
                    "    assert last([3, 2, 1]) == 1\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_index_toggle_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "index_toggle_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "index_toggle_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["index_toggle_candidates_tried"] == 0
    assert all(c["kind"] != "index_toggle_edit" for c in off["candidate_records"])
