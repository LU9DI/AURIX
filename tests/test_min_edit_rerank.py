"""Min-edit ranking: pure permutation, opt-in only."""
from aurix.evaluation.slotfill import _min_edit_rerank, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def _e(rendered, implausible=0):
    return {"rendered": rendered, "implausible": implausible, "line_index": 1}


def test_smallest_edit_first_implausible_last_ties_stable():
    lines = ["def f(a, b):\n", "    return a - b\n"]
    pool = [_e("return a + b + c + d"), _e("return a + b"),
            _e("return a - b", 1), _e("return b - a")]
    out = _min_edit_rerank(pool, lines)
    assert [e["rendered"] for e in out] == [
        "return a + b", "return b - a", "return a + b + c + d",
        "return a - b"]


def test_opt_in_default_off_same_outcome():
    src = "def f(a, b):\n    return a - b\n"
    inst = SkillInstance(
        instance_id="min-edit-smoke", module_name="candidate", source=src,
        test_source="from candidate import f\n"
                    "def test_f():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_min_edit_rerank=True)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
