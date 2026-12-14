"""Kind-RR head10: head exact default, tail round-robin, opt-in only."""
from aurix.evaluation.slotfill import _kind_round_robin, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def _e(rendered, kind):
    return {"rendered": rendered, "implausible": 0, "line_index": 1, "kind": kind}


def test_head_preserved_tail_cycles_kinds():
    pool = [_e(f"h{i}", "a") for i in range(10)] + [
        _e("a1", "a"), _e("a2", "a"), _e("b1", "b")]
    out = pool[:10] + _kind_round_robin(pool[10:], "kind")
    assert [e["rendered"] for e in out] == (
        [f"h{i}" for i in range(10)] + ["a1", "b1", "a2"])
    assert sorted(e["rendered"] for e in out) == sorted(
        e["rendered"] for e in pool)


def test_opt_in_default_off_same_outcome():
    src = "def f(a, b):\n    return a - b\n"
    inst = SkillInstance(
        instance_id="kind-rr-head10-smoke", module_name="candidate", source=src,
        test_source="from candidate import f\n"
                    "def test_f():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_kind_rr_head10=True)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
    assert on["experimental_kind_rr_head10"] is True
    assert off["experimental_kind_rr_head10"] is False
