"""Feedback por tipo de excecao: tier, protocolo, opt-in."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import (
    _exception_feedback_rerank, _exception_tier, _run_oracle_batch,
    _run_oracle_detailed, propose_slotfill_repair)

INST = SkillInstance(
    instance_id="exc-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n"
                "def test_b():\n    assert f(2, 2) == 4\n")
CORPUS = ["def g(a, b):\n    return a + b\n"]
CRASH = "def f(a, b):\n    return a + missing_name\n"


def _e(rendered, kind="k", line=1, implausible=0):
    return {"rendered": rendered, "implausible": implausible,
            "line_index": line, "kind": kind}


def test_tier_and_rerank_no_signal_no_reorder():
    assert _exception_tier(("AssertionError", "AssertionError")) == 2
    assert _exception_tier(("AssertionError", "TypeError")) == 1
    assert _exception_tier(("TypeError",)) == 0
    assert _exception_tier(()) == 0
    rest = [_e("return x * y * z", kind="z", line=9),
            _e("return a + b + 0")]
    probe = [(_e("return a - b"), ("TypeError",)),
             (_e("return a + b"), ("AssertionError",))]
    out, tier, assert_probes, changed = _exception_feedback_rerank(
        rest, probe)
    assert (tier, assert_probes) == (2, 1) and changed > 0
    assert out[0]["rendered"] == "return a + b + 0"
    out, tier, assert_probes, changed = _exception_feedback_rerank(
        rest, [(_e("return a + b"), ("NameError",))])
    assert (tier, assert_probes, changed) == (0, 0, 0)
    assert out == rest


def test_exception_protocol_batch_and_sequential():
    results, launches = _run_oracle_batch(
        INST, [INST.source, CRASH], 30, exceptions=True)
    assert results[0] == (False, 2, ("AssertionError", "AssertionError"))
    assert results[1][2] == ("NameError", "NameError")
    assert launches == 1
    detailed = _run_oracle_detailed(INST, CRASH, 30,
                                    with_exceptions=True)
    assert detailed[5] == ("NameError", "NameError")
    assert len(_run_oracle_detailed(INST, CRASH, 30)) == 5


def test_opt_in_and_mutual_exclusion():
    on = propose_slotfill_repair(
        INST, CORPUS, confirm=True, max_candidates=50,
        experimental_exception_feedback_rerank=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    assert on["status"] == "verified_proposal"
    assert on["experimental_exception_feedback_rerank"] is True
    assert on["exception_probe_tried"] >= 1
    off = propose_slotfill_repair(INST, CORPUS, confirm=True,
                                  max_candidates=50)
    assert off["experimental_exception_feedback_rerank"] is False
    assert off["exception_probe_tried"] == 0
    with pytest.raises(ValueError, match="mutually exclusive"):
        propose_slotfill_repair(
            INST, CORPUS, confirm=True,
            experimental_exception_feedback_rerank=True,
            experimental_oracle_feedback_rerank=True)
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(
            INST, CORPUS, confirm=True,
            experimental_preset="head10_batch25",
            experimental_exception_feedback_rerank=True)
