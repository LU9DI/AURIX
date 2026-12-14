"""RR conjunto (kind,line) head10: baldes conjuntos, opt-in, fail-closed."""
import pytest

from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import _kind_round_robin, propose_slotfill_repair

INST = SkillInstance(
    instance_id="kind-line-rr-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_f():\n    assert f(1, 2) == 3\n")
CORPUS = ["def g(a, b):\n    return a + b\n"]


def _e(rendered, kind, line):
    return {"rendered": rendered, "implausible": 0,
            "line_index": line, "kind": kind}


def test_joint_buckets_interleave_lines_within_kind():
    pool = [_e("a1", "a", 1), _e("a2", "a", 1), _e("a3", "a", 2)]
    out = _kind_round_robin(pool, ("kind", "line_index"))
    assert [e["rendered"] for e in out] == ["a1", "a3", "a2"]
    # kind-only keeps the flood order (regression anchor)
    out = _kind_round_robin(pool, "kind")
    assert [e["rendered"] for e in out] == ["a1", "a2", "a3"]


def test_opt_in_and_mutual_exclusion():
    on = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_kind_line_rr_head10=True,
        experimental_oracle_batch=True, oracle_batch_size=25)
    assert on["status"] == "verified_proposal"
    assert on["experimental_kind_line_rr_head10"] is True
    off = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50)
    assert off["experimental_kind_line_rr_head10"] is False
    with pytest.raises(ValueError, match="mutually exclusive"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_kind_line_rr_head10=True,
            experimental_kind_rr_head10=True)
    with pytest.raises(ValueError, match="cannot combine"):
        propose_slotfill_repair(INST, CORPUS, confirm=True,
            experimental_preset="head10_batch25",
            experimental_kind_line_rr_head10=True)
