"""Known-arity static elimination: opt-in only, order preserved."""
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import (
    _arity_candidate,
    _arity_context,
    propose_slotfill_repair,
)

SRC = "def helper(a, b=2, *, c):\n    return a + b + c\n\ndef f(x):\n    return helper(x, c=1)\n"
CTX = _arity_context(SRC, "def test_f():\n    pass\n")


def test_local_signature_violations():
    assert _arity_candidate("return helper(1, 2, 3, c=1)", CTX)
    assert _arity_candidate("return helper(1, a=2, c=1)", CTX)
    assert _arity_candidate("return helper(1, z=2, c=1)", CTX)
    assert _arity_candidate("return helper(c=1)", CTX)
    assert _arity_candidate("return helper(1)", CTX)
    assert not _arity_candidate("return helper(1, c=1)", CTX)
    assert not _arity_candidate("return helper(1, 2, c=1)", CTX)
    assert not _arity_candidate("return helper(*x)", CTX)
    assert not _arity_candidate("return x or helper(1)", CTX)


def test_builtin_table_and_shadowing():
    assert _arity_candidate("return len(x, y)", CTX)
    assert _arity_candidate("return len()", CTX)
    assert not _arity_candidate("return len(x)", CTX)
    assert not _arity_candidate("return sorted(x, key=y)", CTX)
    shadowed = _arity_context("len = lambda x, y: x\n", "")
    assert not _arity_candidate("return len(x, y)", shadowed)
    assert _arity_context(SRC, "with pytest.raises(TypeError):\n    pass\n") is None


def test_opt_in_default_off_same_outcome():
    inst = SkillInstance(
        instance_id="arity-smoke", module_name="candidate",
        source="def f(a, b):\n    return a - b\n",
        test_source="from candidate import f\n"
                    "def test_f():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_arity_filter=True)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
    assert on["experimental_arity_filter"] is True
    assert off["experimental_arity_filter"] is False
    assert off["arity_skipped"] == 0
