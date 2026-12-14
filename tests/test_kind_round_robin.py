"""Kind round-robin ranking: pure permutation, opt-in only."""
from aurix.evaluation.slotfill import _kind_round_robin, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def _e(kind, n, implausible=0):
    return {"kind": kind, "implausible": implausible, "n": n}


def test_round_robin_first_appearance_implausible_last():
    pool = [_e("a", 1), _e("a", 2), _e("b", 3), _e("a", 4), _e("c", 5, 1)]
    out = _kind_round_robin(pool)
    assert [(e["kind"], e["n"]) for e in out] == [
        ("a", 1), ("b", 3), ("a", 2), ("a", 4), ("c", 5)]
    assert sorted(e["n"] for e in out) == [1, 2, 3, 4, 5]


def test_opt_in_default_off_same_candidates():
    src = "def f(a, b):\n    return a - b\n"
    inst = SkillInstance(
        instance_id="kind-rr-smoke", module_name="candidate", source=src,
        test_source="from candidate import f\n"
                    "def test_f():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_kind_round_robin=True)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
