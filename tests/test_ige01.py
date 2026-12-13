"""IGE-01 minimal protocol: verified skill, unseen-transfer measurement."""

import pytest

from aurix.evaluation.ige01 import (
    INTENT_COMPARISON_SKILL,
    INTENT_COMPOSED_SKILL,
    INTENT_OPERATOR_SKILL,
    Skill,
    SkillInstance,
    repair_intent_comparison_mismatch,
    repair_intent_composed_mismatch,
    repair_intent_operator_mismatch,
    run_ige01,
)

ACQUISITION = SkillInstance(
    instance_id="acq-add",
    module_name="calculator",
    source='def add(a, b):\n    """Return the sum of two integers."""\n    return a - b\n',
    test_source="from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
)
TRANSFER_SUM = SkillInstance(
    instance_id="transfer-total",
    module_name="pricing",
    source=(
        'def total_price(base, tax):\n    """Return the sum of base and tax."""\n'
        "    return base * tax\n"
    ),
    test_source=(
        "from pricing import total_price\n\n"
        "def test_total():\n    assert total_price(10, 2) == 12\n"
    ),
)
TRANSFER_DIFFERENCE = SkillInstance(
    instance_id="transfer-remaining",
    module_name="stock",
    source=(
        'def remaining(total, used):\n    """Return the difference between total and used."""\n'
        "    return total + used\n"
    ),
    test_source=(
        "from stock import remaining\n\n"
        "def test_remaining():\n    assert remaining(10, 3) == 7\n"
    ),
)
NEGATIVE_CONTROL = SkillInstance(
    instance_id="control-difference-correct",
    module_name="delta",
    source=(
        'def delta(new, old):\n    """Return the difference between new and old."""\n'
        "    return new - old\n"
    ),
    test_source="from delta import delta\n\ndef test_delta():\n    assert delta(9, 4) == 5\n",
)
UNFIXABLE = SkillInstance(
    instance_id="transfer-no-intent",
    module_name="mystery",
    source='def mystery(a, b):\n    """Combine two values."""\n    return a - b\n',
    test_source="from mystery import mystery\n\ndef test_mystery():\n    assert mystery(2, 3) == 5\n",
)


def test_transform_rewrites_only_operator_and_abstains_when_ambiguous():
    assert repair_intent_operator_mismatch(ACQUISITION.source) == (
        'def add(a, b):\n    """Return the sum of two integers."""\n    return a + b\n'
    )
    # Already correct: abstain, never "fix" into a regression.
    assert repair_intent_operator_mismatch(NEGATIVE_CONTROL.source) is None
    # No declared intent: abstain.
    assert repair_intent_operator_mismatch(UNFIXABLE.source) is None
    # Ambiguous intent and multi-function modules: abstain.
    assert repair_intent_operator_mismatch(
        'def f(a, b):\n    """Sum or difference."""\n    return a * b\n'
    ) is None
    assert repair_intent_operator_mismatch(ACQUISITION.source + ACQUISITION.source) is None
    assert repair_intent_operator_mismatch("not python (") is None


def test_verified_skill_transfer_measured_on_unseen_instances():
    report = run_ige01(
        INTENT_OPERATOR_SKILL,
        ACQUISITION,
        [TRANSFER_SUM, TRANSFER_DIFFERENCE, NEGATIVE_CONTROL, UNFIXABLE],
        confirm=True,
    )
    assert report["verified"] is True
    assert report["acquisition"]["status"] == "fixed"
    statuses = {r["instance_id"]: r["status"] for r in report["transfer"]}
    assert statuses == {
        "transfer-total": "fixed",
        "transfer-remaining": "fixed",
        "control-difference-correct": "not_applied",
        "transfer-no-intent": "not_applied",
    }
    summary = report["transfer_summary"]
    assert summary["fixed"] == 2
    assert summary["regressed"] == 0
    assert summary["baseline_passed"] == 1
    assert summary["candidate_passed"] == 3


def test_unverified_skill_is_not_exercised_on_transfer():
    broken = Skill(name="broken", description="does nothing", transform=lambda s: None)
    report = run_ige01(broken, ACQUISITION, [TRANSFER_SUM], confirm=True)
    assert report["verified"] is False
    assert report["transfer"] == []
    # A baseline that already passes proves nothing and must not verify.
    report = run_ige01(INTENT_OPERATOR_SKILL, NEGATIVE_CONTROL, [TRANSFER_SUM], confirm=True)
    assert report["verified"] is False
    assert report["transfer"] == []


def test_regressing_skill_is_measured_not_hidden():
    def vandalise(source: str) -> str:
        return (
            source.replace("- b", "+ b")
            .replace("+ used", "- used")
            .replace("- old", "+ old")
        )

    skill = Skill(name="vandal", description="flips operators blindly", transform=vandalise)
    report = run_ige01(skill, ACQUISITION, [NEGATIVE_CONTROL], confirm=True)
    assert report["verified"] is True
    assert report["transfer"][0]["status"] == "regressed"
    assert report["transfer_summary"]["regressed"] == 1


def test_unseen_enforcement_and_confirmation():
    with pytest.raises(PermissionError):
        run_ige01(INTENT_OPERATOR_SKILL, ACQUISITION, [TRANSFER_SUM])
    # Replaying the acquisition instance as transfer is refused by digest,
    # even under a different id.
    replay = SkillInstance(
        instance_id="replay",
        module_name=ACQUISITION.module_name,
        source=ACQUISITION.source,
        test_source=ACQUISITION.test_source,
    )
    with pytest.raises(ValueError, match="not unseen"):
        run_ige01(INTENT_OPERATOR_SKILL, ACQUISITION, [replay], confirm=True)
    with pytest.raises(ValueError, match="Duplicate instance id"):
        run_ige01(INTENT_OPERATOR_SKILL, ACQUISITION, [ACQUISITION], confirm=True)
    with pytest.raises(ValueError, match="transfer instances"):
        run_ige01(INTENT_OPERATOR_SKILL, ACQUISITION, [], confirm=True)


# --- Second skill: intent/comparison mismatch -------------------------------

CMP_ACQUISITION = SkillInstance(
    instance_id="acq-at-most",
    module_name="limits",
    source=(
        'def within_limit(n):\n    """Return True if n is at most 10."""\n'
        "    return n < 10\n"
    ),
    test_source=(
        "from limits import within_limit\n\n"
        "def test_boundary():\n    assert within_limit(10)\n    assert not within_limit(11)\n"
    ),
)
CMP_TRANSFER = SkillInstance(
    instance_id="transfer-at-least",
    module_name="quota",
    source=(
        'def enough(n):\n    """Return True if n is at least 5."""\n'
        "    return n > 5\n"
    ),
    test_source=(
        "from quota import enough\n\n"
        "def test_boundary():\n    assert enough(5)\n    assert not enough(4)\n"
    ),
)


def test_comparison_skill_rewrites_only_operator():
    fixed = repair_intent_comparison_mismatch(CMP_ACQUISITION.source)
    assert fixed is not None and "return n <= 10" in fixed
    # Longest phrase is one intent, not "less than" + "equal to".
    src = 'def ok(n):\n    """True if n is less than or equal to 3."""\n    return n < 3\n'
    assert "return n <= 3" in (repair_intent_comparison_mismatch(src) or "")
    src = 'def ok(n):\n    """True if n is not equal to 3."""\n    return n == 3\n'
    assert "return n != 3" in (repair_intent_comparison_mismatch(src) or "")
    # Same intent repeated / restated with a synonym is one declaration.
    src = 'def ok(n):\n    """True if n is at least 3, at least the floor."""\n    return n > 3\n'
    assert "return n >= 3" in (repair_intent_comparison_mismatch(src) or "")
    src = 'def ok(n):\n    """True if n is less than or equal to 3, at most 3."""\n    return n < 3\n'
    assert "return n <= 3" in (repair_intent_comparison_mismatch(src) or "")


def test_comparison_skill_abstains_on_ambiguity():
    cases = [
        # No declared intent.
        'def ok(n):\n    """Check n."""\n    return n < 10\n',
        # Two intents.
        'def ok(n):\n    """At most 10 and at least 1."""\n    return n < 10\n',
        # Already correct.
        'def ok(n):\n    """True if n is at most 10."""\n    return n <= 10\n',
        # Chained comparison.
        'def ok(n):\n    """True if n is at most 10."""\n    return 0 < n < 10\n',
        # Non-comparison return.
        'def ok(n):\n    """True if n is at most 10."""\n    return bool(n)\n',
        # Identity comparison is not a declared-intent operator.
        'def ok(n):\n    """True if n is equal to 10."""\n    return n is 10\n',
    ]
    for src in cases:
        assert repair_intent_comparison_mismatch(src) is None, src


def test_comparison_skill_verified_and_transfers():
    report = run_ige01(
        INTENT_COMPARISON_SKILL, CMP_ACQUISITION, [CMP_TRANSFER], confirm=True
    )
    assert report["verified"] is True
    assert report["transfer_summary"]["fixed"] == 1
    assert report["transfer_summary"]["regressed"] == 0


COMP_ACQUISITION = SkillInstance(
    instance_id="acq-sum-at-most",
    module_name="budget",
    source='def fits(a, b):\n    """True if the sum is at most 10."""\n    return a - b < 10\n',
    test_source="from budget import fits\n\ndef test_b():\n    assert fits(6, 4)\n    assert not fits(6, 5)\n",
)
COMP_TRANSFER = SkillInstance(
    instance_id="transfer-product-at-least",
    module_name="area",
    source='def big(a, b):\n    """True if the product is at least 20."""\n    return a + b > 20\n',
    test_source="from area import big\n\ndef test_b():\n    assert big(5, 4)\n    assert not big(5, 3)\n",
)


def test_composed_skill_rewrites_both_operators():
    fixed = repair_intent_composed_mismatch(COMP_ACQUISITION.source)
    assert fixed is not None and "return a + b <= 10" in fixed


def test_composed_skill_abstains_unless_both_mismatch():
    cases = [
        # Fully correct: negative control.
        'def ok(a, b):\n    """True if the sum is at most 10."""\n    return a + b <= 10\n',
        # Only comparison mismatches: single skill's job.
        'def ok(a, b):\n    """True if the sum is at most 10."""\n    return a + b < 10\n',
        # Only arithmetic mismatches.
        'def ok(a, b):\n    """True if the sum is at most 10."""\n    return a - b <= 10\n',
        # Missing comparison intent.
        'def ok(a, b):\n    """True if the sum fits."""\n    return a - b < 10\n',
        # Bare BinOp return is not the composed shape.
        'def ok(a, b):\n    """Return the sum, at most 10."""\n    return a - b\n',
    ]
    for src in cases:
        assert repair_intent_composed_mismatch(src) is None, src


def test_composed_skill_verified_and_transfers():
    report = run_ige01(
        INTENT_COMPOSED_SKILL, COMP_ACQUISITION, [COMP_TRANSFER], confirm=True
    )
    assert report["verified"] is True
    assert report["transfer_summary"]["fixed"] == 1
    assert report["transfer_summary"]["regressed"] == 0


def test_intent_words_need_word_boundaries():
    # "summary"/"production" contain sum/product as substrings but declare
    # no arithmetic intent: both skills must abstain, not rewrite.
    src = 'def f(a, b):\n    """Return the summary value."""\n    return a - b\n'
    assert repair_intent_operator_mismatch(src) is None
    src2 = 'def f(a, b):\n    """True if production is at most 10."""\n    return a + b < 10\n'
    assert repair_intent_composed_mismatch(src2) is None


def test_comparison_phrases_need_word_boundaries():
    # "format least"/"unequal to" contain comparison phrases as substrings
    # but declare no comparison intent: abstain, do not rewrite.
    src = 'def g(a, b):\n    """Format least significant first."""\n    return a < b\n'
    assert repair_intent_comparison_mismatch(src) is None
    src2 = 'def g(a, b):\n    """True when a is unequal to b."""\n    return a == b\n'
    assert repair_intent_comparison_mismatch(src2) is None


def test_negated_intent_declares_nothing():
    # "not the sum" / "never at least" negate the intent: abstain.
    src = 'def f(a, b):\n    """Return a minus b, not the sum."""\n    return a - b\n'
    assert repair_intent_operator_mismatch(src) is None
    src2 = 'def g(a, b):\n    """True when a is never at least b."""\n    return a < b\n'
    assert repair_intent_comparison_mismatch(src2) is None
    # Negation of one intent leaves the other declared.
    src3 = 'def f(a, b):\n    """Return the difference, not the sum."""\n    return a + b\n'
    assert repair_intent_operator_mismatch(src3) is not None
    # Negation scope must not leak past a clause boundary onto the
    # intent that IS declared.
    src4 = 'def f(a, b):\n    """Not the sum, return the product."""\n    return a + b\n'
    assert "a * b" in repair_intent_operator_mismatch(src4)
    src5 = 'def f(a, b):\n    """Not the sum but the product."""\n    return a + b\n'
    assert "a * b" in repair_intent_operator_mismatch(src5)


def test_operator_rewrite_with_non_ascii_identifier():
    # AST col offsets are byte offsets: a Greek identifier must not
    # shift the operator span into abstention or corruption.
    src = 'def f(\u03b1, b):\n    """Return the product."""\n    return \u03b1 + b\n'
    assert "return \u03b1 * b" in repair_intent_operator_mismatch(src)


def test_async_function_intent_mismatch_repaired():
    # async def declares intent the same way; abstaining left a verified
    # shape unrepaired in all three skills.
    src = 'async def f(a, b):\n    """Return the sum."""\n    return a - b\n'
    assert "return a + b" in repair_intent_operator_mismatch(src)
    src2 = 'async def g(a, b):\n    """True if a is at most b."""\n    return a < b\n'
    assert "return a <= b" in repair_intent_comparison_mismatch(src2)
    src3 = 'async def h(a, b):\n    """True if the sum is at most 10."""\n    return a - b < 10\n'
    assert "return a + b <= 10" in repair_intent_composed_mismatch(src3)


def test_nested_function_return_is_not_outer_intent():
    # The outer docstring declares nothing about a nested function's
    # return: all three skills must abstain, not rewrite inner code.
    src = 'def outer(a, b):\n    """Return the sum."""\n    def inner():\n        return a - b\n'
    assert repair_intent_operator_mismatch(src) is None
    src2 = 'def outer(a, b):\n    """True if a is at most b."""\n    def inner():\n        return a < b\n'
    assert repair_intent_comparison_mismatch(src2) is None
    src3 = 'def outer(a, b):\n    """True if the sum is at most 10."""\n    def inner():\n        return a - b < 10\n'
    assert repair_intent_composed_mismatch(src3) is None


def test_negated_negation_phrase_declares_nothing():
    # "never not equal to" / "not no more than" negate a phrase that
    # itself starts with a negation: abstain, do not rewrite.
    src = 'def g(a, b):\n    """True when a is never not equal to b."""\n    return a == b\n'
    assert repair_intent_comparison_mismatch(src) is None
    src2 = 'def g(a, b):\n    """True when a is not no more than b."""\n    return a >= b\n'
    assert repair_intent_comparison_mismatch(src2) is None
    # The un-negated phrases still declare their intent.
    src3 = 'def g(a, b):\n    """True when a is not equal to b."""\n    return a == b\n'
    assert "return a != b" in repair_intent_comparison_mismatch(src3)
    src4 = 'def g(a, b):\n    """True when a is no more than b."""\n    return a >= b\n'
    assert "return a <= b" in repair_intent_comparison_mismatch(src4)


def test_contraction_negation_declares_nothing():
    # "doesn't/isn't/don’t return the sum" negates the intent; the
    # contraction was not recognised and the operator got rewritten.
    for doc in ("Doesn't return the sum.", "This isn't the sum.",
                "Don\u2019t return the sum."):
        src = f'def g(a, b):\n    """{doc}"""\n    return a - b\n'
        assert repair_intent_operator_mismatch(src) is None
    src = 'def g(a, b):\n    """Return the sum."""\n    return a - b\n'
    assert "return a + b" in repair_intent_operator_mismatch(src)


def test_cannot_negation_declares_nothing():
    # "cannot return the sum" negates the intent like a contraction;
    # it was not recognised and the operator got rewritten.
    src = 'def g(a, b):\n    """Cannot return the sum."""\n    return a - b\n'
    assert repair_intent_operator_mismatch(src) is None
    src = 'def g(a, b):\n    """Cannot be at least b."""\n    return a < b\n'
    assert repair_intent_comparison_mismatch(src) is None
    src = 'def g(a, b):\n    """Return the sum."""\n    return a - b\n'
    assert "return a + b" in repair_intent_operator_mismatch(src)


def test_exclusion_negation_declares_nothing():
    # "anything except the sum" / "rather than the sum" exclude the
    # intent; neither was recognised and the operator got rewritten.
    src = 'def g(a, b):\n    """Return anything except the sum."""\n    return a - b\n'
    assert repair_intent_operator_mismatch(src) is None
    src = 'def g(a, b):\n    """Return the product rather than the sum."""\n    return a - b\n'
    assert "return a * b" in repair_intent_operator_mismatch(src)
    src = 'def g(a, b):\n    """Return the sum rather than the difference."""\n    return a - b\n'
    assert "return a + b" in repair_intent_operator_mismatch(src)


def test_instead_of_negation_declares_nothing():
    # "anything but" / "other than" excluded the intent but rewrote the
    # operator; "X instead of Y" was ambiguous and abstained entirely.
    src = 'def g(a, b):\n    """Return anything but the sum."""\n    return a - b\n'
    assert repair_intent_operator_mismatch(src) is None
    src = 'def g(a, b):\n    """Return something other than the sum."""\n    return a - b\n'
    assert repair_intent_operator_mismatch(src) is None
    src = 'def g(a, b):\n    """Return the product instead of the sum."""\n    return a - b\n'
    assert "return a * b" in repair_intent_operator_mismatch(src)
    src = 'def g(a, b):\n    """Return the sum instead of the difference."""\n    return a - b\n'
    assert "return a + b" in repair_intent_operator_mismatch(src)
