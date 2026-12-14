"""Off-by-one family: int +/-1 only, opt-in, default untouched."""
from aurix.evaluation.slotfill import (
    _off_by_one_candidates,
    propose_slotfill_repair,
)
from aurix.evaluation.ige01 import SkillInstance


def test_int_neighbours_position_order():
    # cap 1/line: only the first neighbour (+1 of the first literal)
    assert _off_by_one_candidates("return items[:10]") == ["return items[:11]"]
    assert _off_by_one_candidates("return a[0] + b[2]") == ["return a[1] + b[2]"]


def test_non_int_and_strings_untouched():
    assert _off_by_one_candidates("return f('a1', 2.5, True)") == []
    assert _off_by_one_candidates("return name") == []


def _instance():
    return SkillInstance(
        instance_id="off-by-one-smoke", module_name="candidate",
        source="def head(items):\n    return items[:5]\n",
        test_source="from candidate import head\n"
                    "def test_head():\n"
                    "    assert head(list(range(20))) == list(range(3 + 3))\n",
    )


def test_opt_in_generates_off_by_one_repair_default_off():
    corpus = ["def f(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                 max_candidates=50,
                                 experimental_off_by_one=True)
    assert on["status"] == "verified_proposal"
    assert on["proposal_kind"] == "off_by_one_edit"
    assert "items[:6]" in on["proposal"]
    assert on["off_by_one_candidates_tried"] >= 1
    off = propose_slotfill_repair(_instance(), corpus, confirm=True,
                                  max_candidates=50)
    assert off["experimental_off_by_one"] is False
    assert off["off_by_one_candidates_tried"] == 0
    assert all(r["kind"] != "off_by_one_edit"
               for r in off["candidate_records"])


def test_late_slot_post40_preserves_first40():
    corpus = [f"def g{i}(items):\n    return items[:{i}] + items[{i}]\n"
              for i in range(30)]
    inst = SkillInstance(
        instance_id="late-slot-smoke", module_name="candidate",
        source="def head(items):\n    return items[:5]\n",
        test_source="from candidate import head\n"
                    "def test_head():\n"
                    "    assert head(list(range(20))) == list(range(999))\n")
    default = propose_slotfill_repair(inst, corpus, confirm=True,
                                      max_candidates=50)
    late = propose_slotfill_repair(
        inst, corpus, confirm=True, max_candidates=50,
        experimental_off_by_one_late_slot=True)
    assert [c["rendered"] for c in late["candidate_records"][:40]] == \
        [c["rendered"] for c in default["candidate_records"][:40]]
    assert [c["order"] for c in late["candidate_records"]
            if c["kind"] == "off_by_one_edit"] == [41]
    assert late["candidates_tried"] == 50
