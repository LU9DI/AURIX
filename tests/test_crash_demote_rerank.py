"""Crash-demote demote-only: ordem preset protegida, sem promover."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _crash_demote_rerank, propose_slotfill_repair

INST = SkillInstance(
    instance_id="crash-demote-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_a():\n    assert f(1, 2) == 3\n"
                "def test_b():\n    assert f(2, 2) == 4\n")
CORPUS = ["def g(a, b):\n    return a + b\n"]


def _e(rendered, kind="k", line=1, implausible=0):
    return {"rendered": rendered, "implausible": implausible,
            "line_index": line, "kind": kind}


def test_demote_only_preserves_relative_order_and_tiers():
    crash = _e("return a + missing_name")
    near = _e("return a + missing_name + 0")
    far = _e("return x * y * z", kind="z", line=9)
    implausible = _e("return a + missing_name", implausible=1)
    rest = [near, far, implausible]
    out, crash_probes, demoted = _crash_demote_rerank(
        rest, [(crash, ("NameError", "NameError")),
               (_e("return a - b"), ("AssertionError",))])
    # near demoted behind far (preset relative order kept in groups);
    # implausible stays in its own tier, never promoted ahead.
    assert [e["rendered"] for e in out] == [
        far["rendered"], near["rendered"], implausible["rendered"]]
    assert (crash_probes, demoted) == (1, 2)
    # No crash probe (assert/mixed/empty): order untouched.
    for exc in [("AssertionError",), ("AssertionError", "TypeError"), ()]:
        out, crash_probes, demoted = _crash_demote_rerank(
            rest, [(crash, exc)])
        assert out == rest and (crash_probes, demoted) == (0, 0)
    # Dissimilar crash: nothing demoted.
    out, crash_probes, demoted = _crash_demote_rerank(
        [far], [(crash, ("TypeError",))])
    assert out == [far] and (crash_probes, demoted) == (1, 0)


def test_opt_in_and_mutual_exclusion():
    on = propose_slotfill_repair(
        INST, CORPUS, confirm=True, max_candidates=50,
        experimental_crash_demote_rerank=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    assert on["status"] == "verified_proposal"
    assert on["experimental_crash_demote_rerank"] is True
    assert on["crash_probe_tried"] >= 1
    off = propose_slotfill_repair(INST, CORPUS, confirm=True,
                                  max_candidates=50)
    assert off["experimental_crash_demote_rerank"] is False
    assert off["crash_probe_tried"] == 0 and off["crash_demoted"] == 0
    with pytest.raises(ValueError, match="mutually exclusive"):
        propose_slotfill_repair(
            INST, CORPUS, confirm=True,
            experimental_crash_demote_rerank=True,
            experimental_exception_feedback_rerank=True)
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(
            INST, CORPUS, confirm=True,
            experimental_preset="head10_batch25",
            experimental_crash_demote_rerank=True)
