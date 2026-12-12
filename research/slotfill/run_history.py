"""Measure slotfill on real history defects, without docstring guidance.

Origin: research/slotfill/README.md, specified next step after the
type-plausible ranking (PR #30): "defeitos reais de histórico sem
docstring-guia, medido contra o mesmo orçamento" (300 candidates).

Each instance is the parent version of a real one-line fix commit in this
repository, extracted verbatim (enclosing function plus the constants /
helpers it needs), with docstrings removed so no docstring names the
missing operation:

- ``ignored-case``: parent of da4714e ("make ignored directory policy
  case-insensitive"); the fix casefolds both sides in ``_is_ignored``.
- ``hunks-check``: parent of d1a4ddb ("fail loudly when git history cannot
  be read"); the fix flips ``check=False`` to ``check=True`` in ``hunks``.
- ``snapshot-name``: parent of a9c96a9 ("avoid publishing local snapshot
  paths"); the fix replaces ``"snapshot_path": str(root)`` with
  ``"snapshot_name": root.name``.
- ``hunks-patch``: parent of 4759e9f ("include patches when extracting
  git hunks"); the fix adds ``"-p"`` to the ``git log`` command (parser body trimmed
  to the command and its return; the defect is the command line).
- ``jsonl-newline``: parent of 6f769b7 ("write valid JSONL line
  endings"); the fix writes a real newline instead of a literal
  backslash-n after each JSON row (write loop extracted verbatim).
- ``candidate-cap``: parent of 98d882f ("candidate window cap
  100->500"); the clamp line is verbatim from ``aurix/memory/sqlite.py``
  inside a disclosed minimal wrapper (the enclosing search needs a DB);
  both files holding the fixed line today are excluded from its corpus.

The last three were added after the generator was calibrated on the
first three, and the generator/ranking/budget were NOT changed for
them: this is the held-out check the slotfill README specified
("mais defeitos reais de histórico (n maior, sem calibrar neles)").

The oracle tests are written from the fix semantics (that is the known
test-oracle setting of this benchmark, disclosed, not hidden). The corpus
is 50 real repository Python files under the same 300-candidate budget;
per instance, the generator module and the file that contains the fixed
line today are excluded, so a repair cannot copy its own correct line.
Other corpus files may still contain similar lines/fragments -- that is
the legitimate recall being measured.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from aurix import __version__
from aurix.evaluation.ige01 import SkillInstance
from aurix.evaluation.slotfill import corpus_from_workspace, propose_slotfill_repair

# (instance, file(s) excluded from its corpus because they hold the fixed line)
INSTANCES: list[tuple[SkillInstance, str]] = [
    (
        SkillInstance(
            instance_id="ignored-case-da4714e",
            module_name="ignored_target",
            source=(
                "from pathlib import Path\n\n"
                "IGNORED_DIRS = {\n"
                '    ".git", ".venv", "node_modules", "__pycache__", ".aurix",\n'
                '    "dist", "build", ".mypy_cache", ".ruff_cache", ".ssh",\n'
                '    ".aws", ".azure", ".gnupg", ".docker", ".kube",\n'
                '    ".terraform", ".pulumi",\n'
                "}\n\n\n"
                "def _is_ignored(relative: Path) -> bool:\n"
                "    return any(part in IGNORED_DIRS for part in relative.parts)\n"
            ),
            test_source=(
                "from pathlib import Path\n"
                "from ignored_target import _is_ignored\n\n"
                "def test_ignored():\n"
                "    assert _is_ignored(Path('.git/config'))\n"
                "    assert _is_ignored(Path('.GIT/config'))\n"
                "    assert _is_ignored(Path('Node_Modules/pkg/index.js'))\n"
                "    assert not _is_ignored(Path('src/main.py'))\n"
            ),
        ),
        "aurix/tools/workspace.py",
    ),
    (
        SkillInstance(
            instance_id="hunks-check-d1a4ddb",
            module_name="hunks_target",
            source=(
                "import subprocess\n\n\n"
                "def hunks(repo):\n"
                '    cmd = ["git", "-C", repo, "log", "--no-merges", "-U0", '
                '"--format=@@C %H\\t%s"]\n'
                "    out = subprocess.run(cmd, capture_output=True, text=True, "
                'errors="replace", check=False).stdout\n'
                "    commit = msg = path = None\n"
                "    add = []\n"
                "    dele = []\n\n"
                "    def flush():\n"
                "        nonlocal add, dele\n"
                "        if commit and path and (add or dele):\n"
                "            r = (commit, msg, path, dele, add)\n"
                "        else:\n"
                "            r = None\n"
                "        add, dele = [], []\n"
                "        return r\n\n"
                "    for line in out.splitlines():\n"
                '        if line.startswith("@@C "):\n'
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                '            commit, msg = line[4:].split("\\t", 1)\n'
                "            path = None\n"
                '        elif line.startswith("+++ "):\n'
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                '            path = line[6:] if line.startswith("+++ b/") else None\n'
                '        elif line.startswith("@@ "):\n'
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                '        elif path and line.startswith("+") and not '
                'line.startswith("+++"):\n'
                "            add.append(line[1:])\n"
                '        elif path and line.startswith("-") and not '
                'line.startswith("---"):\n'
                "            dele.append(line[1:])\n"
                "    r = flush()\n"
                "    if r:\n"
                "        yield r\n"
            ),
            test_source=(
                "from types import SimpleNamespace\n"
                "import hunks_target as m\n\n"
                "def test_hunks_fails_loudly():\n"
                "    calls = []\n"
                "    def fake_run(cmd, **kwargs):\n"
                "        calls.append(kwargs)\n"
                "        return SimpleNamespace(stdout='')\n"
                "    m.subprocess = SimpleNamespace(run=fake_run)\n"
                "    assert list(m.hunks('repo')) == []\n"
                "    assert calls and calls[0].get('check') is True\n"
            ),
        ),
        "research/coverage-study/classify.py",
    ),
    (
        SkillInstance(
            instance_id="snapshot-name-a9c96a9",
            module_name="snapshot_target",
            source=(
                "import subprocess\n"
                "from pathlib import Path\n"
                "from urllib.parse import urlsplit, urlunsplit\n\n\n"
                "def git(repo, *args):\n"
                "    return subprocess.run(\n"
                '        ["git", "-C", str(repo), *args],\n'
                "        check=True,\n"
                "        capture_output=True,\n"
                "        text=True,\n"
                '        errors="replace",\n'
                "    ).stdout.strip()\n\n\n"
                "def safe_origin(origin):\n"
                '    if not origin or "://" not in origin:\n'
                "        return origin\n"
                "    parsed = urlsplit(origin)\n"
                "    if parsed.username is None and parsed.password is None:\n"
                "        return origin\n"
                '    host = parsed.hostname or ""\n'
                "    if parsed.port is not None:\n"
                '        host = f"{host}:{parsed.port}"\n'
                "    return urlunsplit((parsed.scheme, host, parsed.path, "
                "parsed.query, parsed.fragment))\n\n\n"
                "def snapshot_metadata(repo):\n"
                '    root = Path(git(repo, "rev-parse", "--show-toplevel")).resolve()\n'
                "    try:\n"
                '        origin = safe_origin(git(root, "remote", "get-url", "origin"))\n'
                "    except subprocess.CalledProcessError:\n"
                "        origin = None\n"
                "    return {\n"
                '        "snapshot_path": str(root),\n'
                '        "origin_url": origin,\n'
                '        "snapshot_commit": git(root, "rev-parse", "HEAD"),\n'
                '        "is_shallow": git(root, "rev-parse", '
                '"--is-shallow-repository") == "true",\n'
                '        "history_depth_commits": int(git(root, "rev-list", '
                '"--count", "HEAD")),\n'
                "    }\n"
            ),
            test_source=(
                "import snapshot_target as m\n\n"
                "def test_snapshot_metadata_hides_local_path():\n"
                "    def fake_git(repo, *args):\n"
                "        if args[-1] == '--show-toplevel':\n"
                "            return '/tmp/secret-place/repo'\n"
                "        if 'remote' in args:\n"
                "            raise m.subprocess.CalledProcessError(1, 'git')\n"
                "        if 'rev-list' in args:\n"
                "            return '3'\n"
                "        if args[-1] == 'HEAD':\n"
                "            return 'abc123'\n"
                "        if '--is-shallow-repository' in args:\n"
                "            return 'false'\n"
                "        return '3'\n"
                "    m.git = fake_git\n"
                "    result = m.snapshot_metadata('repo')\n"
                "    assert result.get('snapshot_name') == 'repo'\n"
                "    assert 'snapshot_path' not in result\n"
                "    assert '/tmp/secret-place' not in str(result)\n"
            ),
        ),
        "research/coverage-study/run_study.py",
    ),
    (
        SkillInstance(
            instance_id="hunks-patch-4759e9f",
            module_name="hunks_patch_target",
            source=(
                "import subprocess\n\n\n"
                "def hunks(repo):\n"
                '    cmd = ["git", "-C", repo, "log", "--no-merges", "-U0", '
                '"--format=@@C %H\\t%s"]\n'
                "    out = subprocess.run(cmd, capture_output=True, text=True, "
                'errors="replace", check=True).stdout\n'
                "    return out.splitlines()\n"
            ),
            test_source=(
                "from types import SimpleNamespace\n"
                "import hunks_patch_target as m\n\n"
                "def test_hunks_requests_patches():\n"
                "    calls = []\n"
                "    def fake_run(cmd, **kwargs):\n"
                "        calls.append(cmd)\n"
                "        return SimpleNamespace(stdout='')\n"
                "    m.subprocess = SimpleNamespace(run=fake_run)\n"
                "    assert m.hunks('repo') == []\n"
                "    assert calls and calls[0][:4] == ['git', '-C', 'repo', 'log']\n"
                "    assert '-p' in calls[0][4:]\n"
            ),
        ),
        "research/coverage-study/classify.py",
    ),
    (
        SkillInstance(
            instance_id="jsonl-newline-6f769b7",
            module_name="jsonl_target",
            source=(
                "import json\n\n\n"
                "def write_rows(rows, stream):\n"
                "    for row in rows:\n"
                '        stream.write(json.dumps(row, ensure_ascii=False, '
                'sort_keys=True) + "\\\\n")\n'
            ),
            test_source=(
                "import io\n"
                "import json\n"
                "from jsonl_target import write_rows\n\n"
                "def test_write_rows_real_newlines():\n"
                "    stream = io.StringIO()\n"
                "    write_rows([{'a': 1}, {'b': 2}], stream)\n"
                "    text = stream.getvalue()\n"
                "    assert text.endswith(chr(10))\n"
                "    assert chr(92) + 'n' not in text\n"
                "    lines = text.splitlines()\n"
                "    assert [json.loads(line) for line in lines] == "
                "[{'a': 1}, {'b': 2}]\n"
            ),
        ),
        "research/coverage-study/run_study.py",
    ),
    (
        SkillInstance(
            instance_id="candidate-cap-98d882f",
            module_name="cap_target",
            source=(
                "def candidate_limit(limit):\n"
                "    limit = max(1, min(int(limit), 100))\n"
                "    return limit\n"
            ),
            test_source=(
                "from cap_target import candidate_limit\n\n"
                "def test_candidate_limit_cap():\n"
                "    assert candidate_limit(10) == 10\n"
                "    assert candidate_limit(500) == 500\n"
                "    assert candidate_limit(999) == 500\n"
                "    assert candidate_limit(0) == 1\n"
            ),
        ),
        ["aurix/memory/sqlite.py", "aurix/memory/postgres.py"],
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-limit", type=int, default=50)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    if not 1 <= args.corpus_limit <= 200:
        parser.error("--corpus-limit must be between 1 and 200")
    root = Path(__file__).resolve().parents[2]
    results = []
    for instance, target_file in INSTANCES:
        excluded = [target_file] if isinstance(target_file, str) else list(target_file)
        corpus = corpus_from_workspace(
            root,
            limit=args.corpus_limit,
            exclude=["aurix/evaluation/slotfill.py", *excluded],
        )
        result = propose_slotfill_repair(instance, corpus, confirm=True)
        result = {k: v for k, v in result.items() if k != "proposal"}
        result["excluded_from_corpus"] = target_file
        result["corpus_modules"] = len(corpus)
        results.append(result)
        print(
            result["instance_id"],
            result["status"],
            "tried",
            result["candidates_tried"],
            "composed",
            result["composed_candidates_tried"],
            result["proposal_kind"],
            result["proposal_line"],
        )
    report = {
        "protocol": "slotfill-real-history-defects-no-docstring-guide",
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus_limit": args.corpus_limit,
        "candidate_budget": 300,
        "results": results,
        "limitations": [
            "Six real one-line fix commits, parent code extracted verbatim "
            "with docstrings removed; oracle tests written from the fix "
            "semantics (known test-oracle setting, disclosed).",
            "Corpus is current repository Python files; the generator module "
            "and each target's own file (holding the fixed line today) are "
            "excluded per instance, but similar lines elsewhere remain "
            "legitimate recall.",
            "n=6 one-line defects is a measurement under protocol, not a "
            "generalisation rate and not parity with frontier agents.",
            "A verified proposal is for review; nothing is applied.",
        ],
    }
    out = args.output or Path(__file__).with_name(
        "results-history-n6-2026-12-11.json"
    )
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
