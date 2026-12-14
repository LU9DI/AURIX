"""Feedback do oraculo: testes passados, rerank por similaridade, opt-in."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import (
    _feedback_rerank, _run_oracle_batch, propose_slotfill_repair)

INST = SkillInstance(
    instance_id="feedback-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n"
                "def test_b():\n    assert f(2, 2) == 4\n"
                "def test_c():\n    assert f(3, 2) == 5\n")
CORPUS = ["def g(a, b):\n    return a + b\n"]


def _e(rendered, kind="k", line=1, implausible=0):
    return {"rendered": rendered, "implausible": implausible,
            "line_index": line, "kind": kind}


def test_detailed_batch_reports_passed_names():
    partial = "def f(a, b):\n    return a + b if a < 3 else 0\n"
    results, launches = _run_oracle_batch(
        INST, [INST.source, partial], 30, detailed=True)
    assert results[0] == (False, 3, 0, ())
    assert results[1] == (False, 3, 2, ("test_a", "test_b"))
    assert launches == 1
    plain, _ = _run_oracle_batch(INST, [INST.source], 30)
    assert plain == [(False, 3)]


def test_feedback_rerank_promotes_similar_to_best_partial():
    probe = [(_e("return a - b"), 1, ("test_b",)),
             (_e("return a + b"), 2, ("test_a", "test_b"))]
    rest = [_e("return x * y * z", kind="z", line=9),
            _e("return a + b + 0"),
            _e("return a + b", implausible=1)]
    out, best, changed = _feedback_rerank(rest, probe)
    assert best == 2 and changed > 0
    assert out[0]["rendered"] == "return a + b + 0"
    assert out[-1]["implausible"] == 1
    assert sorted(id(e) for e in out) == sorted(id(e) for e in rest)


def test_opt_in_and_mutual_exclusion():
    on = propose_slotfill_repair(
        INST, CORPUS, confirm=True, max_candidates=50,
        experimental_oracle_feedback_rerank=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    assert on["status"] == "verified_proposal"
    assert on["experimental_oracle_feedback_rerank"] is True
    assert on["feedback_probe_tried"] >= 1
    off = propose_slotfill_repair(INST, CORPUS, confirm=True,
                                  max_candidates=50)
    assert off["experimental_oracle_feedback_rerank"] is False
    assert off["feedback_probe_tried"] == 0
    with pytest.raises(ValueError, match="mutually exclusive"):
        propose_slotfill_repair(
            INST, CORPUS, confirm=True,
            experimental_oracle_feedback_rerank=True,
            experimental_kind_rr_head10=True)
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(
            INST, CORPUS, confirm=True,
            experimental_preset="head10_batch25",
            experimental_oracle_feedback_rerank=True)
