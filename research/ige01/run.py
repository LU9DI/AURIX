"""Execute AURIX-IGE-01 at minimal scale and write the measured result.

Origin: research/cpu-only-agent/README.md, specified next step 2 (PR #19 is
documentation only; nothing is copied from it). One deterministic skill is
acquired/verified on one instance and its transfer is measured on unseen
instances (distinct digests enforced by the harness), including a negative
control that must remain unchanged and an instance with no declared intent
where the skill must abstain.
"""

from __future__ import annotations

import json
from pathlib import Path

from aurix.evaluation.ige01 import INTENT_OPERATOR_SKILL, SkillInstance, run_ige01

ACQUISITION = SkillInstance(
    instance_id="acq-add",
    module_name="calculator",
    source='def add(a, b):\n    """Return the sum of two integers."""\n    return a - b\n',
    test_source="from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
)
TRANSFER = [
    SkillInstance(
        instance_id="transfer-total-price",
        module_name="pricing",
        source=(
            'def total_price(base, tax):\n    """Return the sum of base and tax."""\n'
            "    return base * tax\n"
        ),
        test_source=(
            "from pricing import total_price\n\n"
            "def test_total():\n    assert total_price(10, 2) == 12\n"
        ),
    ),
    SkillInstance(
        instance_id="transfer-remaining-stock",
        module_name="stock",
        source=(
            'def remaining(total, used):\n'
            '    """Return the difference between total and used."""\n'
            "    return total + used\n"
        ),
        test_source=(
            "from stock import remaining\n\n"
            "def test_remaining():\n    assert remaining(10, 3) == 7\n"
        ),
    ),
    SkillInstance(
        instance_id="transfer-area",
        module_name="geometry",
        source=(
            'def area(width, height):\n    """Return the product of width and height."""\n'
            "    return width + height\n"
        ),
        test_source=(
            "from geometry import area\n\ndef test_area():\n    assert area(3, 4) == 12\n"
        ),
    ),
    SkillInstance(
        instance_id="control-difference-correct",
        module_name="delta",
        source=(
            'def delta(new, old):\n    """Return the difference between new and old."""\n'
            "    return new - old\n"
        ),
        test_source=(
            "from delta import delta\n\ndef test_delta():\n    assert delta(9, 4) == 5\n"
        ),
    ),
    SkillInstance(
        instance_id="transfer-no-declared-intent",
        module_name="mystery",
        source='def mystery(a, b):\n    """Combine two values."""\n    return a - b\n',
        test_source=(
            "from mystery import mystery\n\n"
            "def test_mystery():\n    assert mystery(2, 3) == 5\n"
        ),
    ),
]


def main() -> None:
    report = run_ige01(INTENT_OPERATOR_SKILL, ACQUISITION, TRANSFER, confirm=True)
    out = Path(__file__).with_name("results-2026-12-11.json")
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    summary = report["transfer_summary"]
    print(
        f"verified={report['verified']} transfer fixed={summary['fixed']}/"
        f"{summary['instances']} regressed={summary['regressed']} "
        f"candidate_passed={summary['candidate_passed']} "
        f"baseline_passed={summary['baseline_passed']} -> {out.name}"
    )


if __name__ == "__main__":
    main()
