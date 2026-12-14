"""Cap8/kind head10: particao, opt-in, fail-closed, continuacao fresca."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _kind_cap_tail, propose_slotfill_repair

INST = SkillInstance(
    instance_id="kind-cap-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_f():\n    assert f(1, 2) == 3\n")
CORPUS = ["def g(a, b):\n    return a + b\n"]


def _e(rendered, kind, implausible=0):
    return {"rendered": rendered, "implausible": implausible,
            "line_index": 1, "kind": kind}


def test_cap_partition_overflow_and_implausible_defer():
    tail = [_e(f"a{i}", "a") for i in range(10)] + [
        _e("b1", "b"), _e("x1", "b", implausible=1)]
    capped, deferred = _kind_cap_tail(tail)
    assert [e["rendered"] for e in capped] == (
        [f"a{i}" for i in range(8)] + ["b1"])
    assert [e["rendered"] for e in deferred] == ["a8", "a9", "x1"]
    assert len(capped) + len(deferred) == len(tail)


def test_opt_in_and_mutual_exclusion():
    on = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_kind_cap_head10=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    assert on["status"] == "verified_proposal"
    assert on["experimental_kind_cap_head10"] is True
    assert on["kind_cap_deferred"] >= 0
    off = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50)
    assert off["experimental_kind_cap_head10"] is False
    assert off["kind_cap_deferred"] == 0
    with pytest.raises(ValueError, match="mutually exclusive"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_kind_cap_head10=True,
            experimental_kind_rr_head10=True)
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_preset="head10_batch25",
            experimental_kind_cap_head10=True)
