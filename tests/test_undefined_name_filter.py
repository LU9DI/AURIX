"""Undefined-name static elimination: opt-in only, order preserved."""
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import (
    _static_filter_context,
    _undefined_name_candidate,
    propose_slotfill_repair,
)

BOUND = frozenset({"a", "b", "len"})


def test_flags_name_bound_nowhere():
    assert _undefined_name_candidate("return missing + a", BOUND)
    assert _undefined_name_candidate("return missing or a", BOUND)
    assert not _undefined_name_candidate("return a + b", BOUND)
    assert not _undefined_name_candidate("return len(a)", BOUND)


def test_conditional_positions_never_flagged():
    assert not _undefined_name_candidate("return a or missing", BOUND)
    assert not _undefined_name_candidate("return a if b else missing", BOUND)
    assert not _undefined_name_candidate(
        "return [missing for i in a]", BOUND)
    assert not _undefined_name_candidate("return a < b < missing", BOUND)
    assert not _undefined_name_candidate("x: Missing = a", BOUND)
    assert not _undefined_name_candidate("return lambda: missing", BOUND)


def test_context_guards():
    src = "def f(a):\n    try:\n        return a\n    except Exception:\n        return 0\n"
    bound, try_lines = _static_filter_context(src, "def test_f():\n    pass\n")
    assert "a" in bound and "f" in bound and 2 in try_lines
    assert _static_filter_context(src, "with pytest.raises(ValueError):\n    pass\n") is None
    assert _static_filter_context("from x import *\n", "") is None
    assert _static_filter_context("def f():\n    return eval('1')\n", "") is None


def test_opt_in_default_off_same_outcome():
    src = "def f(a, b):\n    return a - b\n"
    inst = SkillInstance(
        instance_id="undef-smoke", module_name="candidate", source=src,
        test_source="from candidate import f\n"
                    "def test_f():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    on = propose_slotfill_repair(inst, corpus, confirm=True,
        max_candidates=50, experimental_undefined_name_filter=True)
    off = propose_slotfill_repair(inst, corpus, confirm=True, max_candidates=50)
    assert on["status"] == off["status"] == "verified_proposal"
    assert on["experimental_undefined_name_filter"] is True
    assert off["experimental_undefined_name_filter"] is False
    assert off["undefined_name_skipped"] == 0
