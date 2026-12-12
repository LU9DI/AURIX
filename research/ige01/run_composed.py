"""Composition of the two IGE-01 skills, same protocol.

Recorded open item in research/ige01/README.md: skill composition.
Acquisition + unseen transfer (distinct digests enforced), including a
fully-correct negative control and a half-correct abstention (single
skills' job). Synthetic single-module instances: a transfer count under
protocol, not a generalisation rate.
"""

from __future__ import annotations

import json
from pathlib import Path

from aurix.evaluation.ige01 import INTENT_COMPOSED_SKILL, SkillInstance, run_ige01


def _i(instance_id, module, source, test):
    return SkillInstance(instance_id, module, source, test)


ACQUISITION = _i(
    "acq-sum-at-most", "budget",
    'def fits(a, b):\n    """True if the sum is at most 10."""\n    return a - b < 10\n',
    "from budget import fits\n\ndef test_b():\n    assert fits(6, 4)\n    assert not fits(6, 5)\n",
)
TRANSFER = [
    _i(
        "transfer-product-at-least", "area",
        'def big(a, b):\n    """True if the product is at least 20."""\n    return a + b > 20\n',
        "from area import big\n\ndef test_b():\n    assert big(5, 4)\n    assert not big(5, 3)\n",
    ),
    _i(
        "transfer-difference-less-than", "gap",
        'def close(a, b):\n    """True if the difference is less than 3."""\n    return a + b <= 3\n',
        "from gap import close\n\ndef test_b():\n    assert close(5, 3)\n    assert not close(6, 3)\n",
    ),
    _i(
        "transfer-sum-greater-or-equal", "quota2",
        'def reached(a, b):\n    """True if the sum is greater than or equal to 100."""\n    return a * b > 100\n',
        "from quota2 import reached\n\ndef test_b():\n    assert reached(60, 40)\n    assert not reached(60, 39)\n",
    ),
    _i(
        "control-both-correct", "cap2",
        'def under(a, b):\n    """True if the sum is at most 3."""\n    return a + b <= 3\n',
        "from cap2 import under\n\ndef test_b():\n    assert under(1, 2)\n    assert not under(2, 2)\n",
    ),
    _i(
        "transfer-half-correct-abstain", "half",
        'def fits2(a, b):\n    """True if the sum is at most 10."""\n    return a + b < 10\n',
        "from half import fits2\n\ndef test_b():\n    assert fits2(6, 4)\n",
    ),
]


def main() -> None:
    report = run_ige01(INTENT_COMPOSED_SKILL, ACQUISITION, TRANSFER, confirm=True)
    out = Path(__file__).with_name("results-composed-2026-12-12.json")
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    s = report["transfer_summary"]
    print(
        f"verified={report['verified']} transfer fixed={s['fixed']}/{s['instances']} "
        f"regressed={s['regressed']} candidate_passed={s['candidate_passed']} "
        f"baseline_passed={s['baseline_passed']} -> {out.name}"
    )


if __name__ == "__main__":
    main()
