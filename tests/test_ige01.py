"""IGE-01 minimal protocol: verified skill, unseen-transfer measurement."""

import pytest

from aurix.evaluation.ige01 import (
    INTENT_OPERATOR_SKILL,
    Skill,
    SkillInstance,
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
