"""Antonym-call family: callable identity swap, opt-in late slot only."""
from aurix.evaluation.slotfill import _antonym_candidates, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def test_pairs_and_strings_untouched():
    assert _antonym_candidates("return min(a, b)") == ["return max(a, b)"]
    assert _antonym_candidates("return s.upper()") == ["return s.lower()"]
    assert _antonym_candidates('x = "min("') == []
    assert _antonym_candidates("return f(a)") == []


def test_opt_in_late_slot_default_off():
    src = ("def pick(a, b):\n"
           + "".join(f"    x{i} = {i} < {i + 10}\n" for i in range(12))
           + "    return min(a, b)\n")
    inst = SkillInstance(
        instance_id="antonym-smoke", module_name="candidate", source=src,
        test_source="from candidate import pick\n"
                    "def test_p():\n"
                    "    assert pick(1, 2) == 2\n"
                    "    assert pick(5, 3) == 5\n"
                    "    assert pick(4, 4) == 4\n")
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_antonym_late_slot=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "antonym_edit"
    orders = [c["order"] for c in on["candidate_records"]
              if c["kind"] == "antonym_edit"]
    assert orders and all(o > 40 for o in orders)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert off["antonym_candidates_tried"] == 0
    assert all(c["kind"] != "antonym_edit" for c in off["candidate_records"])
