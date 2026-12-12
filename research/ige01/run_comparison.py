"""Second IGE-01 skill: intent/comparison mismatch, same protocol.

Recorded next step in research/ige01/README.md was more than one skill
(real-commit instances remain open). Acquisition + unseen transfer
(distinct digests enforced), including a correct negative control and a
no-declared-intent abstention. Synthetic single-module instances: a
transfer count under protocol, not a generalisation rate.
"""

from __future__ import annotations

import json
from pathlib import Path

from aurix.evaluation.ige01 import INTENT_COMPARISON_SKILL, SkillInstance, run_ige01


def _instance(instance_id, module, source, test):
    return SkillInstance(instance_id, module, source, test)


ACQUISITION = _instance(
    "acq-at-most", "limits",
    'def within_limit(n):\n    """Return True if n is at most 10."""\n    return n < 10\n',
    "from limits import within_limit\n\ndef test_b():\n    assert within_limit(10)\n    assert not within_limit(11)\n",
)
TRANSFER = [
    _instance(
        "transfer-at-least", "quota",
        'def enough(n):\n    """Return True if n is at least 5."""\n    return n > 5\n',
        "from quota import enough\n\ndef test_b():\n    assert enough(5)\n    assert not enough(4)\n",
    ),
    _instance(
        "transfer-less-than", "age",
        'def is_minor(age):\n    """Return True if age is less than 18."""\n    return age <= 18\n',
        "from age import is_minor\n\ndef test_b():\n    assert is_minor(17)\n    assert not is_minor(18)\n",
    ),
    _instance(
        "transfer-greater-or-equal", "score",
        'def passed(score):\n    """Return True if score is greater than or equal to 60."""\n    return score > 60\n',
        "from score import passed\n\ndef test_b():\n    assert passed(60)\n    assert not passed(59)\n",
    ),
    _instance(
        "control-at-most-correct", "cap",
        'def under_cap(n):\n    """Return True if n is at most 3."""\n    return n <= 3\n',
        "from cap import under_cap\n\ndef test_b():\n    assert under_cap(3)\n    assert not under_cap(4)\n",
    ),
    _instance(
        "transfer-no-declared-intent", "mystery_cmp",
        'def check(n):\n    """Check n against the threshold."""\n    return n < 10\n',
        "from mystery_cmp import check\n\ndef test_b():\n    assert check(10)\n",
    ),
]


def main() -> None:
    report = run_ige01(INTENT_COMPARISON_SKILL, ACQUISITION, TRANSFER, confirm=True)
    out = Path(__file__).with_name("results-comparison-2026-12-12.json")
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    s = report["transfer_summary"]
    print(
        f"verified={report['verified']} transfer fixed={s['fixed']}/{s['instances']} "
        f"regressed={s['regressed']} candidate_passed={s['candidate_passed']} "
        f"baseline_passed={s['baseline_passed']} -> {out.name}"
    )


if __name__ == "__main__":
    main()
