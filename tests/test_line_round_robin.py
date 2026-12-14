"""Line round-robin ranking: pure permutation, opt-in only."""
from aurix.evaluation.slotfill import _kind_round_robin, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def _e(rendered, line, implausible=0):
    return {"rendered": rendered, "implausible": implausible,
            "line_index": line, "kind": "x"}


def test_cycles_lines_implausible_last_within_line_stable():
    pool = [_e("a1", 1), _e("a2", 1), _e("a3", 1), _e("b1", 2),
            _e("c1", 3, 1), _e("b2", 2)]
    out = _kind_round_robin(pool, "line_index")
    assert [e["rendered"] for e in out] == ["a1", "b1", "a2", "b2", "a3", "c1"]


def test_opt_in_default_off_same_outcome():
    src = "def f(a, b):\n    return a - b\n"
    inst = SkillInstance(
        instance_id="line-rr-smoke", module_name="candidate", source=src,
        test_source="from candidate import f\n"
                    "def test_f():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_line_round_robin=True)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
