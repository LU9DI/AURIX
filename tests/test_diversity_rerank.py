"""Diversity max-min rerank: pure permutation, opt-in only."""
from aurix.evaluation.slotfill import _diversity_rerank, propose_slotfill_repair
from aurix.evaluation.ige01 import SkillInstance


def _e(rendered, implausible=0):
    return {"rendered": rendered, "implausible": implausible,
            "line_index": 1, "kind": "x"}


def test_seed_first_far_candidate_before_near_duplicate():
    pool = [_e("return a + b"), _e("return a + c"), _e("raise ValueError(x)"),
            _e("return a + b + 1", implausible=1)]
    out = _diversity_rerank(pool)
    assert [e["rendered"] for e in out] == [
        "return a + b", "raise ValueError(x)", "return a + c",
        "return a + b + 1"]
    assert sorted(e["rendered"] for e in out) == sorted(
        e["rendered"] for e in pool)


def test_opt_in_default_off_same_outcome():
    src = "def f(a, b):\n    return a - b\n"
    inst = SkillInstance(
        instance_id="diversity-smoke", module_name="candidate", source=src,
        test_source="from candidate import f\n"
                    "def test_f():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_diversity_rerank=True)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
    assert on["experimental_diversity_rerank"] is True
    assert off["experimental_diversity_rerank"] is False
