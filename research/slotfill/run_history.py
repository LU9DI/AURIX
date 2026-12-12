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

The next three were added after the generator was calibrated on the
first three, and the generator/ranking/budget were NOT changed for
them: that was the held-out check the slotfill README specified
("mais defeitos reais de histórico (n maior, sem calibrar neles)").
They scored 0/3; anchored literal edits were then designed from them
(declared calibration, 6/6). The next three were the held-out round
for that mechanism (0/3 again); in-scope helper-call edits were then
designed from them (declared calibration, 9/9). The next three were
the held-out round for that mechanism (0/3 again; the falsy-vs-None
toggle was then designed from one of them, declared calibration,
10/12, the other two diagnosed and deliberately not adjusted). The
final three below are held-out round 4: unused real fix commits whose
core is one line, in files distinct from every earlier instance,
added with NO generator/ranking/budget change and no calibration on
them. Selection was by that rule in commit order, not by repair
shape: e4eb0fb was skipped because its file (``rea.py``) is the
fa7bb5f file, and 502ba2f because its fix is an added counter/break
with no one-line defective core. Subexpression deletion was then
designed from the round-4 diagnosis (declared calibration, 12/15).
The final three below are held-out round 5 for that mechanism,
added with NO generator/ranking/budget change (``slotfill.py`` hash
identical before/after) and no calibration on them. Selection rule,
declared before measuring: the newest unused fix commits with an
extractable one-line defective core, in commit order -- the
distinct-file pool of earlier rounds is exhausted, so files may
repeat an earlier instance (disclosed relaxation), and 502ba2f is
still skipped (no one-line core):

- ``extension-case``: parent of 5b1e9e4 ("normalize ignored source
  directories and extensions"); only the extension line is extracted,
  in a disclosed minimal wrapper (the directory line of that commit is
  not part of this instance).
- ``sensitive-patch``: parent of c76b64c ("refuse sensitive targets
  using workspace policy"); the defective predicate line verbatim in a
  disclosed wrapper, with the workspace policy helper it should call
  provided as scaffold (both files holding the fixed logic excluded
  from its corpus).
- ``origin-credentials``: parent of 41742f6 ("redact credentials from
  snapshot origins"); ``safe_origin`` from that commit provided as
  scaffold, metadata function trimmed to the origin field with ``git``
  injected (disclosed).
- ``origin-query``: parent of 7c95611 ("redact query secrets from
  origin metadata"); ``safe_origin`` verbatim without docstring, core
  is the return line keeping ``parsed.query``/``parsed.fragment``
  (the commit also dropped the no-credentials early return; the
  oracle covers the credential-bearing return-line core, disclosed).
- ``ssrf-port``: parent of c1132dc ("reject embedded-private IPv6 and
  malformed URLs in SSRF guard"); the ``parsed.port or expected_port``
  line verbatim in a disclosed minimal wrapper (explicit ``:0`` was
  silently reinterpreted as the default port).
- ``ollama-url``: parent of 12958b3 ("bound responses, ignore proxy
  env, validate Ollama URL"); ``validate_provider_base_url`` from
  that commit provided verbatim as scaffold (docstring removed),
  defective base-url line in a disclosed minimal wrapper.
- ``rea-descendant``: parent of fa7bb5f ("terminate descendants
  outliving the direct child on timeout"); the defective guard line
  verbatim in a disclosed minimal wrapper (the signal body trimmed
  to the group-signal call; descendants leaked when the direct child
  had already exited).
- ``knowledge-sensitive``: parent of ac7da5f ("skip sensitive files
  using workspace policy"); the parent exclusion line verbatim in a
  disclosed minimal wrapper, with the commit's ``policy_path`` line
  and compact workspace-policy helpers as scaffold (the known fix
  combines the policy check into that one condition line; the commit
  wrote it as a separate ``if``).
- ``command-allowlist``: parent of 114c105 ("hardened git, no
  workspace .env, exact command allowlist, bounded execution"); the
  prefix-match allowlist line and ``DEFAULT_ALLOWED`` verbatim in a
  disclosed minimal wrapper (prefix matching let ``ruff check --fix``
  and ``pytest -p <plugin>`` through).
- ``rea-query``: parent of e4eb0fb ("reject option-like investigation
  queries"); the defective ``argv_tail.append(query.strip())`` line
  verbatim in a disclosed minimal wrapper (the commit's two query
  branches merged), with the commit's ``_validated_query`` helper as
  scaffold verbatim without docstring.
- ``deleted-path``: parent of 3cf2d07 ("resolve deleted-file paths
  from diff headers"); the parent ``hunks`` parser verbatim without
  comments (a deleted file after a modified one inherited the
  previous file's path; the commit also flushed on the ``---``
  header, disclosed, not part of the one-line core).
- ``brace-slot``: parent of ce6a781 ("fix brace-literal slot
  crash"); the defective ``literal_tokens`` line verbatim in a
  disclosed trimmed ``Mold`` (property becomes a method), with the
  commit's ``_SLOT_PARTS`` constant as scaffold.

Condition extension was then designed from the round-4 diagnosis
(declared calibration on ``knowledge-sensitive``). The final
three below are held-out round 6 for that mechanism, added with NO
generator/ranking/budget change and no calibration on them, and first
measured that way (``results-history-n21-2026-12-12.json``: round 6
0/3, and the calibration case itself still exhausted the budget --
the correct pair was generated but diluted behind near-duplicate
extensions of the predicate nested inside ``any(... for ...)``).
Extension was then restricted to outermost predicates (a term cannot
mention the comprehension target, so the nested form is a
near-duplicate), a calibration-side fix from that diagnosis, not from
round 6; the re-measurement
(``results-history-n21-condition-extension-2026-12-12.json``) is
therefore a regression check for round 6, not a pristine held-out
claim. Selection rule, declared
before measuring: the remaining unused non-test production commits
with a modified (not merely added) one-line defective core, in
commit order -- test-only commits, the adf37b1 import commit, the
pure-addition commits 39c5ef6/e4744d6 and 502ba2f (no one-line
core) are skipped by that rule. Disclosed overlap: the remaining
pool is guard-hardening commits, so two of the three forms overlap
the extension family; this round measures that pool, not general
held-out defects:

- ``revalidate-journal``: e7d16e4 ("revalidate target state after
  reversal journal write"); the preflight guard line verbatim in a
  disclosed minimal wrapper, with the commit's snapshot/baseline
  scaffold (the commit added a second guard after the journal
  write; the core is that guard missing the snapshot conjunct).
- ``exact-applied-state``: 9bb2be4 ("require exact applied state
  before proposal reversal"); the parent guard line verbatim in a
  disclosed minimal wrapper, with the commit's staged/changed/
  actual-targets lines as scaffold.
- ``retain-deleted-hunks``: parent of ff1f2c0 ("retain deleted-file
  hunks"); the parent ``hunks`` parser verbatim without comments,
  with the commit's ``--- a/`` capture compacted as scaffold (the
  core is the ``+++`` line discarding the captured path).

Full-signature helper calls were then declared as a general form from
the accumulated held-out diagnosis (rounds 1-6: 0/18, generation not
ranking; two remaining forms are a helper defined in the target that
needs two arguments or a required keyword). The final three below are
held-out round 7 for that mechanism, added after the generator was
frozen (``slotfill.py`` SHA-256 ``fd2b0860...``) with NO generator,
ranking or budget change and no calibration on them. Selection rule,
declared before measuring: the modified-one-line pool is exhausted,
so round 7 is exactly the three commits earlier rounds skipped by
rule as pure additions with no modified defective core -- ``39c5ef6``
and ``e4744d6`` (pure additions) and ``502ba2f`` (added counter/break)
-- in commit order, with the missing statement extracted as a
disclosed ``pass`` placeholder or missing guard conjunct, following
the ``deleted-path``/``revalidate-journal`` precedent. Disclosed
overlap: ``e4744d6`` is the same recheck-after-journal pattern as
``revalidate-journal`` in a different operation, so this round
measures that remaining pool, not general held-out defects:

- ``audit-lock-fsync``: 39c5ef6 ("persist audit lock and initial log
  directory entries"); the lock-write lines in a disclosed minimal
  wrapper, the commit's directory-sync helper compacted as scaffold
  recording its calls, the missing sync call as ``pass``.
- ``recheck-journal``: e4744d6 ("recheck repository state after
  persisting patch journal"); the pre-journal guard line verbatim in
  a disclosed minimal wrapper with snapshot/baseline scaffold (the
  commit added a second guard after the journal write; the core is
  that guard missing the snapshot conjunct).
- ``guard-waits``: 502ba2f ("bounded daemon terminates under
  sustained low memory"); the guard-wait loop compacted in a
  disclosed minimal wrapper with a disclosed safety bound so the
  defective version terminates, the missing bound check as ``pass``.


In-scope ingredient substitution was then declared as a general form
in the README after held-out r7 (replace one anchored name/constant
with a bound name, module constant or type-matched neutral, or two
positions with the same neutral; targets/callees never substituted),
before measuring it. The n=24 re-measurement
(``results-history-n24-ingredient-2026-12-12.json``) is a regression /
dilution check on the same 24, not a held-out claim: the real-history
pool of this repository is exhausted (r7 used the last skipped
commits), so no new held-out round exists under this protocol yet.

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
    (
        SkillInstance(
            instance_id="extension-case-5b1e9e4",
            module_name="extension_target",
            source=(
                "from pathlib import Path\n\n\n"
                "def accepts_source(name, extensions):\n"
                "    path = Path(name)\n"
                "    return name.endswith(extensions) and not path.is_symlink()\n"
            ),
            test_source=(
                "from extension_target import accepts_source\n\n"
                "def test_extension_case_insensitive():\n"
                "    assert accepts_source('main.py', ('.py',))\n"
                "    assert accepts_source('Main.PY', ('.py',))\n"
                "    assert accepts_source('main.py', ('.PY',))\n"
                "    assert not accepts_source('main.txt', ('.py',))\n"
                "    assert not accepts_source('mainpy', ('.py',))\n"
                "    assert not accepts_source('main.py.bak', ('.py',))\n"
            ),
        ),
        "aurix/providers/ngram.py",
    ),
    (
        SkillInstance(
            instance_id="sensitive-patch-c76b64c",
            module_name="sensitive_target",
            source=(
                "from pathlib import Path\n\n"
                "SENSITIVE_NAMES = {'.env', 'id_rsa', 'credentials.json'}\n"
                "SENSITIVE_DIRS = {'.ssh', '.aws', '.kube', '.docker'}\n\n\n"
                "def _is_sensitive(path):\n"
                "    name = path.name.lower().split(':', 1)[0].rstrip('. ')\n"
                "    parent_parts = {part.lower() for part in path.parts[:-1]}\n"
                "    return (\n"
                "        name in SENSITIVE_NAMES\n"
                "        or (name.startswith(('.env.', 'id_')) and not name.endswith('.pub'))\n"
                "        or name.endswith(('.pem', '.key', '.tfstate'))\n"
                "        or bool(parent_parts & SENSITIVE_DIRS)\n"
                "    )\n\n\n"
                "def is_sensitive_target(header_path):\n"
                "    return Path(header_path).name.lower() in SENSITIVE_NAMES or "
                "Path(header_path).name.lower().startswith('.env.')\n"
            ),
            test_source=(
                "from sensitive_target import is_sensitive_target\n\n"
                "def test_sensitive_target_policy():\n"
                "    assert is_sensitive_target('.env')\n"
                "    assert is_sensitive_target('.env.local')\n"
                "    assert is_sensitive_target('cert.pem')\n"
                "    assert is_sensitive_target('.kube/config')\n"
                "    assert is_sensitive_target('keys/id_ed25519')\n"
                "    assert not is_sensitive_target('src/main.py')\n"
                "    assert not is_sensitive_target('keys/id_rsa.pub')\n"
            ),
        ),
        ["aurix/tools/patches.py", "aurix/tools/workspace.py"],
    ),
    (
        SkillInstance(
            instance_id="origin-credentials-41742f6",
            module_name="origin_target",
            source=(
                "import subprocess\n"
                "from urllib.parse import urlsplit, urlunsplit\n\n\n"
                "def safe_origin(origin):\n"
                "    if not origin or '://' not in origin:\n"
                "        return origin\n"
                "    parsed = urlsplit(origin)\n"
                "    if parsed.username is None and parsed.password is None:\n"
                "        return origin\n"
                "    host = parsed.hostname or ''\n"
                "    if parsed.port is not None:\n"
                "        host = f'{host}:{parsed.port}'\n"
                "    return urlunsplit((parsed.scheme, host, parsed.path, "
                "parsed.query, parsed.fragment))\n\n\n"
                "def snapshot_metadata(repo, git):\n"
                "    try:\n"
                "        origin = git(repo, 'remote', 'get-url', 'origin')\n"
                "    except subprocess.CalledProcessError:\n"
                "        origin = None\n"
                "    return {'origin_url': origin}\n"
            ),
            test_source=(
                "from origin_target import snapshot_metadata\n\n"
                "def test_origin_credentials_redacted():\n"
                "    def fake_git(repo, *args):\n"
                "        return 'https://user:secret@example.com/repo.git'\n"
                "    result = snapshot_metadata('repo', fake_git)\n"
                "    assert result['origin_url'] == 'https://example.com/repo.git'\n"
                "    assert 'secret' not in str(result)\n"
                "    def plain_git(repo, *args):\n"
                "        return 'https://example.com/repo.git'\n"
                "    assert snapshot_metadata('repo', plain_git)['origin_url'] == "
                "'https://example.com/repo.git'\n"
            ),
        ),
        "research/coverage-study/run_study.py",
    ),
    (
        SkillInstance(
            instance_id="origin-query-7c95611",
            module_name="origin_query_target",
            source=(
                "from urllib.parse import urlsplit, urlunsplit\n\n\n"
                "def safe_origin(origin):\n"
                "    if not origin or '://' not in origin:\n"
                "        return origin\n"
                "    parsed = urlsplit(origin)\n"
                "    if parsed.username is None and parsed.password is None:\n"
                "        return origin\n"
                "    host = parsed.hostname or ''\n"
                "    if parsed.port is not None:\n"
                "        host = f'{host}:{parsed.port}'\n"
                "    return urlunsplit((parsed.scheme, host, parsed.path, "
                "parsed.query, parsed.fragment))\n"
            ),
            test_source=(
                "from origin_query_target import safe_origin\n\n"
                "def test_origin_query_redacted():\n"
                "    result = safe_origin("
                "'https://user:secret@example.com/repo.git?token=abc#frag')\n"
                "    assert result == 'https://example.com/repo.git'\n"
                "    assert 'secret' not in result and 'token' not in result\n"
                "    assert safe_origin('https://example.com/repo.git') == "
                "'https://example.com/repo.git'\n"
                "    assert safe_origin(None) is None\n"
            ),
        ),
        "research/coverage-study/run_study.py",
    ),
    (
        SkillInstance(
            instance_id="ssrf-port-c1132dc",
            module_name="ssrf_port_target",
            source=(
                "def resolve_port(parsed, expected_port):\n"
                "    port = parsed.port or expected_port\n"
                "    if port != expected_port:\n"
                "        raise ValueError('unexpected port')\n"
                "    return port\n"
            ),
            test_source=(
                "from types import SimpleNamespace\n"
                "from ssrf_port_target import resolve_port\n\n"
                "def test_explicit_zero_port_rejected():\n"
                "    assert resolve_port(SimpleNamespace(port=None), 443) == 443\n"
                "    assert resolve_port(SimpleNamespace(port=443), 443) == 443\n"
                "    try:\n"
                "        resolve_port(SimpleNamespace(port=0), 443)\n"
                "    except ValueError:\n"
                "        pass\n"
                "    else:\n"
                "        raise AssertionError('explicit :0 must not become 443')\n"
            ),
        ),
        "aurix/research.py",
    ),
    (
        SkillInstance(
            instance_id="ollama-url-12958b3",
            module_name="ollama_url_target",
            source=(
                "import ipaddress\n"
                "from urllib.parse import urlparse\n\n\n"
                "def validate_provider_base_url(base_url, *, label):\n"
                "    if not isinstance(base_url, str) or not base_url.strip():\n"
                "        raise ValueError(f'{label} base URL must be absolute')\n"
                "    candidate = base_url.strip().rstrip('/')\n"
                "    parsed = urlparse(candidate)\n"
                "    if (parsed.scheme not in {'http', 'https'} or not parsed.hostname\n"
                "            or parsed.username is not None or parsed.query):\n"
                "        raise ValueError(f'{label} base URL must be absolute')\n"
                "    host = parsed.hostname.rstrip('.').lower()\n"
                "    is_loopback = host in {'localhost', 'localhost.localdomain'}\n"
                "    if not is_loopback:\n"
                "        try:\n"
                "            is_loopback = ipaddress.ip_address(host).is_loopback\n"
                "        except ValueError:\n"
                "            is_loopback = False\n"
                "    if parsed.scheme == 'http' and not is_loopback:\n"
                "        raise ValueError(f'Remote {label} endpoints must use HTTPS')\n"
                "    return candidate\n\n\n"
                "def provider_base_url(value):\n"
                "    return (value or 'http://localhost:11434').rstrip('/')\n"
            ),
            test_source=(
                "from ollama_url_target import provider_base_url\n\n"
                "def test_provider_base_url_validated():\n"
                "    assert provider_base_url(None) == 'http://localhost:11434'\n"
                "    assert provider_base_url('http://localhost:11434/') == "
                "'http://localhost:11434'\n"
                "    assert provider_base_url('https://example.com/') == "
                "'https://example.com'\n"
                "    try:\n"
                "        provider_base_url('http://example.com')\n"
                "    except ValueError:\n"
                "        pass\n"
                "    else:\n"
                "        raise AssertionError('remote plain HTTP must be refused')\n"
            ),
        ),
        ["aurix/providers/ollama.py", "aurix/providers/_http.py"],
    ),
    (
        SkillInstance(
            instance_id="rea-descendant-fa7bb5f",
            module_name="rea_descendant_target",
            source=(
                "def cleanup_after_timeout(process, exceeded, timed_out):\n"
                "    signaled = []\n\n"
                "    def _signal_process_group(proc):\n"
                "        signaled.append(proc)\n\n"
                "    if process.poll() is None and (exceeded.is_set() or timed_out):\n"
                "        _signal_process_group(process)\n"
                "    return signaled\n"
            ),
            test_source=(
                "from types import SimpleNamespace\n"
                "from rea_descendant_target import cleanup_after_timeout\n\n"
                "def _process(exit_code):\n"
                "    return SimpleNamespace(poll=lambda: exit_code)\n\n"
                "def _event(is_set):\n"
                "    return SimpleNamespace(is_set=lambda: is_set)\n\n"
                "def test_group_signaled_even_when_child_exited():\n"
                "    exited = _process(0)\n"
                "    assert cleanup_after_timeout(exited, _event(False), True) == [exited]\n"
                "    assert cleanup_after_timeout(exited, _event(True), False) == [exited]\n"
                "    live = _process(None)\n"
                "    assert cleanup_after_timeout(live, _event(False), True) == [live]\n"
                "    assert cleanup_after_timeout(exited, _event(False), False) == []\n"
                "    assert cleanup_after_timeout(live, _event(False), False) == []\n"
            ),
        ),
        "aurix/tools/rea.py",
    ),
    (
        SkillInstance(
            instance_id="knowledge-sensitive-ac7da5f",
            module_name="knowledge_target",
            source=(
                "from pathlib import Path\n\n"
                "EXCLUDED_PARTS = {'.git', '__pycache__'}\n"
                "IGNORED_DIRS = {'.git', '.ssh', '.aws', '.kube', '.docker'}\n"
                "SENSITIVE_NAMES = {'.env', 'id_rsa', 'credentials.json'}\n\n\n"
                "def _is_ignored(path):\n"
                "    return any(part.lower() in IGNORED_DIRS for part in path.parts)\n\n\n"
                "def _is_sensitive(path):\n"
                "    name = path.name.lower()\n"
                "    return (\n"
                "        name in SENSITIVE_NAMES\n"
                "        or name.startswith('.env.')\n"
                "        or name.endswith(('.pem', '.key'))\n"
                "    )\n\n\n"
                "def collect_candidates(root, candidates):\n"
                "    kept = []\n"
                "    for candidate in candidates:\n"
                "        rel_parts = candidate.relative_to(\n"
                "            root if root.is_dir() else root.parent\n"
                "        ).parts\n"
                "        policy_path = candidate.relative_to(\n"
                "            root.parent if root.is_dir() else root.parent.parent\n"
                "        )\n"
                "        if any(part in EXCLUDED_PARTS for part in rel_parts):\n"
                "            continue\n"
                "        kept.append(candidate)\n"
                "    return kept\n"
            ),
            test_source=(
                "from pathlib import Path\n"
                "from knowledge_target import collect_candidates\n\n"
                "def test_sensitive_files_skipped():\n"
                "    root = Path('/data/root')\n"
                "    candidates = [\n"
                "        root / 'notes.md',\n"
                "        root / 'src' / 'main.py',\n"
                "        root / '.env',\n"
                "        root / '.env.local',\n"
                "        root / 'credentials.json',\n"
                "        root / 'cert.pem',\n"
                "        root / '.ssh' / 'config',\n"
                "        root / '.git' / 'config',\n"
                "    ]\n"
                "    assert collect_candidates(root, candidates) == [\n"
                "        root / 'notes.md',\n"
                "        root / 'src' / 'main.py',\n"
                "    ]\n"
                "    ssh_root = Path('/data/.ssh')\n"
                "    assert collect_candidates(ssh_root, [ssh_root / 'config']) == []\n"
            ),
        ),
        ["aurix/knowledge.py", "aurix/tools/workspace.py"],
    ),
    (
        SkillInstance(
            instance_id="command-allowlist-114c105",
            module_name="command_allowlist_target",
            source=(
                "DEFAULT_ALLOWED = {\n"
                '    ("pytest",),\n'
                '    ("python", "-m", "pytest"),\n'
                '    ("ruff", "check"),\n'
                '    ("git", "status", "--short"),\n'
                '    ("git", "diff", "--"),\n'
                "}\n\n\n"
                "def check_command(argv, allowed=None):\n"
                '    if not argv or any("\\x00" in arg for arg in argv):\n'
                '        raise ValueError("Invalid command")\n'
                "    allowed = allowed if allowed is not None else DEFAULT_ALLOWED\n"
                "    if not any(tuple(argv[: len(prefix)]) == prefix for prefix in allowed):\n"
                '        raise PermissionError(f"Command is not on the allowlist: {argv[0]}")\n'
                "    return tuple(argv)\n"
            ),
            test_source=(
                "from command_allowlist_target import check_command\n\n"
                "def _refused(argv):\n"
                "    try:\n"
                "        check_command(argv)\n"
                "    except PermissionError:\n"
                "        return True\n"
                "    return False\n\n"
                "def test_exact_allowlist_only():\n"
                "    assert check_command(['pytest']) == ('pytest',)\n"
                "    assert check_command(['python', '-m', 'pytest']) == "
                "('python', '-m', 'pytest')\n"
                "    assert check_command(['ruff', 'check']) == ('ruff', 'check')\n"
                "    assert check_command(['git', 'status', '--short']) == "
                "('git', 'status', '--short')\n"
                "    assert _refused(['pytest', '-p', 'evil_plugin'])\n"
                "    assert _refused(['ruff', 'check', '--fix'])\n"
                "    assert _refused(['python', '-m', 'pytest', 'tests'])\n"
                "    assert _refused(['git', 'status'])\n"
                "    assert _refused(['git', 'diff', '--', 'HEAD'])\n"
                "    assert _refused(['rm', '-rf', '/'])\n"
            ),
        ),
        "aurix/tools/commands.py",
    ),
    (
        SkillInstance(
            instance_id="rea-query-e4eb0fb",
            module_name="rea_query_target",
            source=(
                "_MAX_QUERY_CHARS = 500\n\n\n"
                "def _validated_query(command, query):\n"
                "    if command in {'search', 'trace'}:\n"
                "        message = f'REA {command} requires a query of "
                "1-{_MAX_QUERY_CHARS} characters'\n"
                "    else:\n"
                "        message = f'REA {command} requires a function "
                "name or address'\n"
                "    if not isinstance(query, str) or not query.strip() "
                "or len(query) > _MAX_QUERY_CHARS:\n"
                "        raise ValueError(message)\n"
                "    stripped = query.strip()\n"
                "    if stripped.startswith('-'):\n"
                "        raise ValueError(\n"
                "            \"REA query must not start with '-'; \"\n"
                "            'option-like queries are refused'\n"
                "        )\n"
                "    return stripped\n\n\n"
                "def query_tail(command, target, query):\n"
                "    argv_tail = [command, str(target)]\n"
                "    if command in {'search', 'trace', 'function', "
                "'decompile', 'xrefs'}:\n"
                "        argv_tail.append(query.strip())\n"
                "    return argv_tail\n"
            ),
            test_source=(
                "from rea_query_target import query_tail\n\n"
                "def _refused(command, query):\n"
                "    try:\n"
                "        query_tail(command, 'target.py', query)\n"
                "    except ValueError:\n"
                "        return True\n"
                "    return False\n\n"
                "def test_option_like_query_refused():\n"
                "    assert query_tail('search', 't.py', ' needle ') == "
                "['search', 't.py', 'needle']\n"
                "    assert query_tail('function', 't.py', 'main') == "
                "['function', 't.py', 'main']\n"
                "    assert query_tail('analyze', 't.py', '-x') == "
                "['analyze', 't.py']\n"
                "    assert _refused('search', '--help')\n"
                "    assert _refused('trace', '-rf')\n"
                "    assert _refused('search', '   ')\n"
                "    assert _refused('search', None)\n"
            ),
        ),
        "aurix/tools/rea.py",
    ),
    (
        SkillInstance(
            instance_id="deleted-path-3cf2d07",
            module_name="deleted_path_target",
            source=(
                "import subprocess\n\n\n"
                "def hunks(repo):\n"
                "    cmd = ['git', '-C', repo, 'log', '--no-merges', '-p', "
                "'-U0', '--format=@@C %H\\t%s']\n"
                "    out = subprocess.run(cmd, capture_output=True, "
                "text=True, errors='replace', check=True).stdout\n"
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
                "        if line.startswith('@@C '):\n"
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                "            commit, msg = line[4:].split('\\t', 1)\n"
                "            path = None\n"
                "        elif line.startswith('--- '):\n"
                "            if line.startswith('--- a/'):\n"
                "                old_path = line[6:]\n"
                "                if path is None:\n"
                "                    path = old_path\n"
                "        elif line.startswith('+++ '):\n"
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                "            if line.startswith('+++ b/'):\n"
                "                path = line[6:]\n"
                "            elif line == '+++ /dev/null':\n"
                "                pass\n"
                "            else:\n"
                "                path = None\n"
                "        elif line.startswith('@@ '):\n"
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                "        elif path and line.startswith('+') and not "
                "line.startswith('+++'):\n"
                "            add.append(line[1:])\n"
                "        elif path and line.startswith('-') and not "
                "line.startswith('---'):\n"
                "            dele.append(line[1:])\n"
                "    r = flush()\n"
                "    if r:\n"
                "        yield r\n"
            ),
            test_source=(
                "from types import SimpleNamespace\n"
                "import deleted_path_target as m\n\n"
                "def test_deleted_file_keeps_its_path():\n"
                "    log = '\\n'.join([\n"
                "        '@@C abc\\tsubject',\n"
                "        '--- a/src/a.py',\n"
                "        '+++ b/src/a.py',\n"
                "        '@@ -1 +1 @@',\n"
                "        '-old',\n"
                "        '+new',\n"
                "        '--- a/src/b.py',\n"
                "        '+++ /dev/null',\n"
                "        '@@ -1 +0,0 @@',\n"
                "        '-gone',\n"
                "    ])\n"
                "    m.subprocess = SimpleNamespace(\n"
                "        run=lambda cmd, **kwargs: SimpleNamespace(stdout=log)\n"
                "    )\n"
                "    rows = list(m.hunks('repo'))\n"
                "    assert [row[2] for row in rows] == ['src/a.py', 'src/b.py']\n"
                "    assert rows[1][3] == ['gone']\n"
            ),
        ),
        "research/coverage-study/classify.py",
    ),
    (
        SkillInstance(
            instance_id="brace-slot-ce6a781",
            module_name="brace_slot_target",
            source=(
                "import re\n\n"
                "_SLOT_PARTS = frozenset({'{name}', '{number}', '{string}'})"
                "\n\n\n"
                "class Mold:\n"
                "    def __init__(self, parts):\n"
                "        self.parts = parts\n\n"
                "    def literal_tokens(self):\n"
                "        return frozenset(\n"
                "            token\n"
                "            for part in self.parts\n"
                "            if not part.startswith('{')\n"
                "            for token in re.findall("
                "r'[A-Za-z_]\\w*|[^\\w\\s]', part)\n"
                "        )\n"
            ),
            test_source=(
                "from brace_slot_target import Mold\n\n"
                "def test_brace_literal_is_not_a_slot():\n"
                "    assert Mold(('return ', '{name}', '')).literal_tokens() "
                "== {'return'}\n"
                "    assert Mold(('{literal}',)).literal_tokens() == "
                "{'{', 'literal', '}'}\n"
                "    assert Mold(('{name}', ' + ', '{number}'))"
                ".literal_tokens() == {'+'}\n"
            ),
        ),
        "aurix/evaluation/slotfill.py",
    ),
    (
        SkillInstance(
            instance_id="revalidate-journal-e7d16e4",
            module_name="revalidate_journal_target",
            source=(
                "def _git_head(root):\n"
                "    return root['head']\n\n\n"
                "def _tracked_status(root):\n"
                "    return root['status']\n\n\n"
                "def _target_state_snapshot(root, targets):\n"
                "    return tuple(root['files'][target] for target in targets)\n\n\n"
                "def revert_after_journal(root, targets, write_journal):\n"
                "    initial_head = _git_head(root)\n"
                "    before_status = _tracked_status(root)\n"
                "    baseline_target_state = _target_state_snapshot(root, targets)\n"
                "    write_journal(root)\n"
                "    if _git_head(root) != initial_head or _tracked_status(root) != before_status:\n"
                "        raise PermissionError('changed after journal')\n"
                "    return 'reverted'\n"
            ),
            test_source=(
                "from revalidate_journal_target import revert_after_journal\n\n"
                "def _root():\n"
                "    return {'head': 'abc', 'status': ' M a.py',\n"
                "            'files': {'a.py': 'patched', 'b.py': 'same'}}\n\n"
                "def _refused(write_journal):\n"
                "    try:\n"
                "        revert_after_journal(_root(), ['a.py'], write_journal)\n"
                "    except PermissionError:\n"
                "        return True\n"
                "    return False\n\n"
                "def test_target_change_after_journal_refused():\n"
                "    assert revert_after_journal(_root(), ['a.py'], lambda root: None) == 'reverted'\n"
                "    def edit_target(root):\n"
                "        root['files']['a.py'] = 'external edit'\n"
                "    assert _refused(edit_target)\n"
                "    def move_head(root):\n"
                "        root['head'] = 'def'\n"
                "    assert _refused(move_head)\n"
            ),
        ),
        "aurix/tools/patches.py",
    ),
    (
        SkillInstance(
            instance_id="exact-applied-state-9bb2be4",
            module_name="exact_applied_state_target",
            source=(
                "def check_reversal_state(status, staged, changed, targets):\n"
                "    actual_targets = sorted(\n"
                "        line for line in changed.stdout.splitlines() if line\n"
                "    )\n"
                "    if status.returncode != 0 or not status.stdout.strip():\n"
                "        raise PermissionError('not exact applied state')\n"
                "    return actual_targets\n"
            ),
            test_source=(
                "from types import SimpleNamespace\n"
                "from exact_applied_state_target import check_reversal_state\n\n"
                "def _result(stdout, returncode=0):\n"
                "    return SimpleNamespace(stdout=stdout, returncode=returncode)\n\n"
                "def _refused(status, staged, changed, targets):\n"
                "    try:\n"
                "        check_reversal_state(status, staged, changed, targets)\n"
                "    except PermissionError:\n"
                "        return True\n"
                "    return False\n\n"
                "def test_exact_applied_state_required():\n"
                "    ok = (_result(' M a.py\\n'), _result(''), _result('a.py\\n'), ['a.py'])\n"
                "    assert check_reversal_state(*ok) == ['a.py']\n"
                "    assert _refused(_result(' M a.py\\n'), _result('a.py\\n'),\n"
                "                    _result('a.py\\n'), ['a.py'])\n"
                "    assert _refused(_result(' M a.py\\n M b.py\\n'), _result(''),\n"
                "                    _result('a.py\\nb.py\\n'), ['a.py'])\n"
                "    assert _refused(_result(''), _result(''), _result(''), ['a.py'])\n"
                "    assert _refused(_result(' M a.py\\n', 1), _result(''),\n"
                "                    _result('a.py\\n'), ['a.py'])\n"
            ),
        ),
        "aurix/tools/patches.py",
    ),
    (
        SkillInstance(
            instance_id="retain-deleted-hunks-ff1f2c0",
            module_name="retain_deleted_hunks_target",
            source=(
                "import subprocess\n\n\n"
                "def hunks(repo):\n"
                "    cmd = ['git', '-C', repo, 'log', '--no-merges', '-p', "
                "'-U0', '--format=@@C %H\\t%s']\n"
                "    out = subprocess.run(cmd, capture_output=True, "
                "text=True, errors='replace', check=True).stdout\n"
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
                "        if line.startswith('@@C '):\n"
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                "            commit, msg = line[4:].split('\\t', 1)\n"
                "            path = None\n"
                "        elif line.startswith('--- a/') and path is None:\n"
                "            path = line[6:]\n"
                "        elif line.startswith('+++ '):\n"
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                "            path = line[6:] if line.startswith('+++ b/') else None\n"
                "        elif line.startswith('@@ '):\n"
                "            r = flush()\n"
                "            if r:\n"
                "                yield r\n"
                "        elif path and line.startswith('+') and not "
                "line.startswith('+++'):\n"
                "            add.append(line[1:])\n"
                "        elif path and line.startswith('-') and not "
                "line.startswith('---'):\n"
                "            dele.append(line[1:])\n"
                "    r = flush()\n"
                "    if r:\n"
                "        yield r\n"
            ),
            test_source=(
                "from types import SimpleNamespace\n"
                "import retain_deleted_hunks_target as m\n\n"
                "def test_deleted_file_hunks_retained():\n"
                "    log = '\\n'.join([\n"
                "        '@@C abc\\tsubject',\n"
                "        '--- a/src/gone.py',\n"
                "        '+++ /dev/null',\n"
                "        '@@ -1 +0,0 @@',\n"
                "        '-gone',\n"
                "        '--- a/src/kept.py',\n"
                "        '+++ b/src/kept.py',\n"
                "        '@@ -1 +1 @@',\n"
                "        '-old',\n"
                "        '+new',\n"
                "    ])\n"
                "    m.subprocess = SimpleNamespace(\n"
                "        run=lambda cmd, **kwargs: SimpleNamespace(stdout=log)\n"
                "    )\n"
                "    rows = list(m.hunks('repo'))\n"
                "    assert [row[2] for row in rows] == ['src/gone.py', 'src/kept.py']\n"
                "    assert rows[0][3] == ['gone']\n"
            ),
        ),
        "research/coverage-study/classify.py",
    ),
    (
        SkillInstance(
            instance_id="audit-lock-fsync-39c5ef6",
            module_name="audit_lock_fsync_target",
            source=(
                "SYNCED = []\n\n\n"
                "def _fsync_directory(path):\n"
                "    SYNCED.append(path)\n\n\n"
                "def persist_lock(metadata, stream, payload):\n"
                "    stream.write(payload)\n"
                "    stream.flush()\n"
                "    pass\n"
                "    return 'locked'\n"
            ),
            test_source=(
                "import audit_lock_fsync_target as m\n\n"
                "def test_lock_directory_entry_persisted():\n"
                "    events = []\n"
                "    class Stream:\n"
                "        def write(self, payload):\n"
                "            events.append(('write', payload))\n"
                "        def flush(self):\n"
                "            events.append(('flush',))\n"
                "    assert m.persist_lock('meta-dir', Stream(), '{\"pid\": 1}') == 'locked'\n"
                "    assert events == [('write', '{\"pid\": 1}'), ('flush',)]\n"
                "    assert m.SYNCED == ['meta-dir']\n"
            ),
        ),
        "aurix/tools/provenance.py",
    ),
    (
        SkillInstance(
            instance_id="recheck-journal-e4744d6",
            module_name="recheck_journal_target",
            source=(
                "def _git_head(root):\n"
                "    return root['head']\n\n\n"
                "def _tracked_status(root):\n"
                "    return root['status']\n\n\n"
                "def _target_state_snapshot(root, targets):\n"
                "    return tuple(root['files'][target] for target in targets)\n\n\n"
                "def apply_after_journal(root, targets, write_journal):\n"
                "    initial_head = _git_head(root)\n"
                "    before_status = _tracked_status(root)\n"
                "    baseline_target_state = _target_state_snapshot(root, targets)\n"
                "    write_journal(root)\n"
                "    if _git_head(root) != initial_head or _tracked_status(root) != before_status:\n"
                "        raise PermissionError('changed after journal')\n"
                "    return 'applied'\n"
            ),
            test_source=(
                "from recheck_journal_target import apply_after_journal\n\n"
                "def test_target_change_after_journal_refused():\n"
                "    root = {'head': 'abc', 'status': '', 'files': {'a.py': 'old'}}\n"
                "    def write_journal(state):\n"
                "        state['files']['a.py'] = 'edited'\n"
                "    try:\n"
                "        apply_after_journal(root, ['a.py'], write_journal)\n"
                "    except PermissionError:\n"
                "        pass\n"
                "    else:\n"
                "        raise AssertionError('target change after journal accepted')\n"
                "    clean = {'head': 'abc', 'status': '', 'files': {'a.py': 'old'}}\n"
                "    assert apply_after_journal(clean, ['a.py'], lambda state: None) == 'applied'\n"
            ),
        ),
        "aurix/tools/patches.py",
    ),
    (
        SkillInstance(
            instance_id="guard-waits-502ba2f",
            module_name="guard_waits_target",
            source=(
                "def run_bounded(max_cycles, max_guard_waits, low_memory, study):\n"
                "    cycles = 0\n"
                "    guard_waits = 0\n"
                "    while cycles < max_cycles and guard_waits <= 10:\n"
                "        if low_memory():\n"
                "            guard_waits += 1\n"
                "            pass\n"
                "            continue\n"
                "        guard_waits = 0\n"
                "        study()\n"
                "        cycles += 1\n"
                "    return cycles, guard_waits\n"
            ),
            test_source=(
                "from guard_waits_target import run_bounded\n\n"
                "def test_bounded_run_terminates_under_low_memory():\n"
                "    studied = []\n"
                "    cycles, guard_waits = run_bounded(2, 3, lambda: True, lambda: studied.append(1))\n"
                "    assert cycles == 0 and studied == []\n"
                "    assert guard_waits == 4\n"
                "    cycles, guard_waits = run_bounded(2, 3, lambda: False, lambda: studied.append(1))\n"
                "    assert cycles == 2 and len(studied) == 2\n"
            ),
        ),
        "aurix/autonomy.py",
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
            "Twenty-four real one-line fix commits, parent code extracted verbatim "
            "with docstrings removed; oracle tests written from the fix "
            "semantics (known test-oracle setting, disclosed).",
            "Corpus is current repository Python files; the generator module "
            "and each target's own file (holding the fixed line today) are "
            "excluded per instance, but similar lines elsewhere remain "
            "legitimate recall.",
            "n=24 one-line defects is a measurement under protocol, not a "
            "generalisation rate and not parity with frontier agents.",
            "A verified proposal is for review; nothing is applied.",
        ],
    }
    out = args.output or Path(__file__).with_name(
        "results-history-n24-ingredient-2026-12-12.json"
    )
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
