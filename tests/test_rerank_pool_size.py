"""rerank_pool_size honrado no rerank (default 100 intacto)."""
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import propose_slotfill_repair

INST = SkillInstance(
    instance_id="pool-size-smoke", module_name="candidate",
    source="def f(a, b):\n    return a - b\n",
    test_source="from candidate import f\n"
                "def test_f():\n    assert f(1, 2) == 3\n")
CORPUS = ["def g(a, b):\n    return a + b\n"
          "def h(a, b):\n    return a * b\n"
          "def i(a, b):\n    return a / b\n"
          "def j(a, b):\n    return a % b\n"]


def test_pool_size_honoured_head10():
    r = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_kind_rr_head10=True,
        rerank_pool_size=5)
    assert r["rerank_pool_generated"] == 5


def test_default_pool_cap_100_and_order_unchanged():
    r = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50, experimental_kind_rr_head10=True)
    assert r["rerank_pool_generated"] <= 100
    off = propose_slotfill_repair(INST, CORPUS, confirm=True,
        max_candidates=50)
    assert off["rerank_pool_generated"] == 0
    assert off["status"] == "verified_proposal"
