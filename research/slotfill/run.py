"""Measure mold/slot generation behind the verifier on the smoke fixtures.

Origin: research/cpu-only-agent/README.md, specified next step 4 (PR #11 is
a stacked draft; nothing copied). The corpus is two small correct modules
written for this measurement; targets are the clamp/slug defect shapes from
benchmarks/autonomous-smoke plus the calculator. A candidate only becomes a
proposal after the instance oracle tests pass in a disposable directory.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from aurix import __version__
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import corpus_from_workspace, propose_slotfill_repair

CORPUS = [
    "def cap(amount, ceiling):\n    if amount > ceiling:\n        return ceiling\n"
    "    return amount\n",
    'def normalise(name):\n    return name.strip().lower().replace(" ", "-")\n',
    "def combine(left, right):\n    return left + right\n",
]

INSTANCES = [
    SkillInstance(
        instance_id="clamp",
        module_name="clamp",
        source=(
            'def clamp(value, low, high):\n'
            '    """Return value bounded to the inclusive [low, high] range."""\n'
            "    if value < low:\n        return low\n"
            "    if value > high:\n        return low\n"
            "    return value\n"
        ),
        test_source=(
            "from clamp import clamp\n\ndef test_clamp():\n"
            "    assert clamp(5, 1, 10) == 5\n    assert clamp(0, 1, 10) == 1\n"
            "    assert clamp(99, 1, 10) == 10\n"
        ),
    ),
    SkillInstance(
        instance_id="slug",
        module_name="slug",
        source=(
            'def slugify(text):\n'
            '    """Return a lowercase, hyphen-separated slug for text."""\n'
            '    return text.strip().replace(" ", "_")\n'
        ),
        test_source=(
            "from slug import slugify\n\ndef test_slug():\n"
            "    assert slugify('Hello World') == 'hello-world'\n"
        ),
    ),
    SkillInstance(
        instance_id="calculator",
        module_name="calculator",
        source='def add(a, b):\n    """Return the sum of two integers."""\n    return a - b\n',
        test_source="from calculator import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--real-corpus",
        action="store_true",
        help="measure against 50 Python files from this repository instead "
        "of the hand-written corpus (same 300-candidate budget)",
    )
    args = parser.parse_args()
    corpus = (
        corpus_from_workspace(Path(__file__).resolve().parents[2], limit=50)
        if args.real_corpus
        else CORPUS
    )
    results = [propose_slotfill_repair(i, corpus, confirm=True) for i in INSTANCES]
    report = {
        "protocol": "mold-slot-behind-verifier",
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus_modules": len(corpus),
        "corpus_kind": "repository-50-files" if args.real_corpus else "hand-written",
        "results": [
            {k: v for k, v in r.items() if k != "proposal"} for r in results
        ],
        "limitations": [
            "Single-line replacements only; structure absent from the corpus "
            "cannot be proposed.",
            "Hand-written corpus is three small modules; the --real-corpus "
            "run uses 50 repository files under the same candidate budget.",
            "A verified proposal is for review; nothing is applied.",
        ],
    }
    out = Path(__file__).with_name(
        "results-real-corpus-2026-12-11.json"
        if args.real_corpus
        else "results-2026-12-11.json"
    )
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in results:
        print(r["instance_id"], r["status"], "tried", r["candidates_tried"], r["proposal_line"])


if __name__ == "__main__":
    main()
