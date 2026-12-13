"""Held-out round 13: new pool from HPSI, no calibration.

Selection rule declared before measuring (statistics only, no diff-shape
inspection): oldest-first non-merge commits of LU9DI/.hpsi; the first
three distinct commits having a production ``.py`` file (not
tests/research) whose diff deletes 1-3 lines and adds at most 20,
taking that commit's smallest-additions such file. That yields exactly
``87164e2`` (hpsi/reader.py 2+/2-), ``d00b350`` (hpsi/format.py 6+/1-)
and ``5685fa1`` (hpsi/__init__.py 7+/3-). The third is docstring/export
only -- no defective core exists to extract -- so it is disclosed and
excluded from measurement, leaving two instances. Generator frozen at
slotfill.py SHA-256
1a5907b0ece8618140dbf331f5cb9eea08db52953d68375a5d4ca15bf3529468;
no generator/ranking/budget change and no calibration on these cases.
Same protocol: parent defective core verbatim (docstrings removed,
disclosed wrappers/scaffold), oracle from fix semantics, corpus 50 real
Aurix Python files, 300-candidate budget.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from aurix import __version__
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import corpus_from_workspace, propose_slotfill_repair

INSTANCES: list[SkillInstance] = [
    SkillInstance(
        instance_id="hpsi-tensor-name-87164e2",
        module_name="hpsi_tensor_name_target",
        source=(
            "import re\n\n"
            "NAME_RE = re.compile(r'\\A[A-Za-z0-9_.\\-]{1,128}\\Z')\n\n\n"
            "def is_valid_tensor_name(name):\n"
            "    return name not in ('.', '..') and NAME_RE.match(name) is not None\n\n\n"
            "class CorruptFileError(Exception):\n"
            "    pass\n\n\n"
            "def check_name(name):\n"
            "    if not NAME_RE.match(name):\n"
            "        raise CorruptFileError(f'invalid tensor name {name!r}')\n"
            "    return name\n"
        ),
        test_source=(
            "import pytest\n"
            "from hpsi_tensor_name_target import CorruptFileError, check_name\n\n"
            "def test_check_name():\n"
            "    assert check_name('weight.0') == 'weight.0'\n"
            "    with pytest.raises(CorruptFileError):\n"
            "        check_name('.')\n"
            "    with pytest.raises(CorruptFileError):\n"
            "        check_name('..')\n"
            "    with pytest.raises(CorruptFileError):\n"
            "        check_name('a/b')\n"
        ),
    ),
    SkillInstance(
        instance_id="hpsi-shape-types-d00b350",
        module_name="hpsi_shape_target",
        source=(
            "class CorruptFileError(Exception):\n"
            "    pass\n\n\n"
            "class Limits:\n"
            "    max_rank = 4\n"
            "    max_dimension = 1000\n\n\n"
            "def shape_elements(shape, limits):\n"
            "    if not (1 <= len(shape) <= limits.max_rank):\n"
            "        raise CorruptFileError(f'rank {len(shape)} outside 1..{limits.max_rank}')\n"
            "    elements = 1\n"
            "    for dim in shape:\n"
            "        if not (1 <= dim <= limits.max_dimension):\n"
            "            raise CorruptFileError(f'dimension {dim} outside 1..{limits.max_dimension}')\n"
            "        elements *= dim\n"
            "    return elements\n"
        ),
        test_source=(
            "import pytest\n"
            "from hpsi_shape_target import CorruptFileError, Limits, shape_elements\n\n"
            "def test_shape():\n"
            "    assert shape_elements((2, 3), Limits()) == 6\n"
            "    with pytest.raises(CorruptFileError):\n"
            "        shape_elements('23', Limits())\n"
            "    with pytest.raises(CorruptFileError):\n"
            "        shape_elements((True, 3), Limits())\n"
            "    with pytest.raises(CorruptFileError):\n"
            "        shape_elements((2.0, 3), Limits())\n"
        ),
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py"]
    )
    results = []
    for instance in INSTANCES:
        result = propose_slotfill_repair(instance, corpus, confirm=True)
        result = {k: v for k, v in result.items() if k != "proposal"}
        result["corpus_modules"] = len(corpus)
        results.append(result)
        print(
            result["instance_id"], result["status"], "tried",
            result["candidates_tried"], "composed",
            result["composed_candidates_tried"], result["proposal_kind"],
            result["proposal_line"],
        )
    report = {
        "protocol": "slotfill-heldout-r13-hpsi-no-docstring-guide",
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus_limit": 50,
        "candidate_budget": 300,
        "round": 13,
        "results": results,
        "limitations": [
            "Selection rule declared before measuring; third selected "
            "commit (5685fa1) is docstring/export only, disclosed and "
            "excluded, leaving two instances.",
            "No generator/ranking/budget change and no calibration.",
            "Oracle tests written from fix semantics, disclosed.",
        ],
    }
    out = args.output or Path(__file__).with_name(
        "results-heldout-r13-hpsi-2026-12-12.json"
    )
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
