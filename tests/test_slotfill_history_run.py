"""Gate for the real-history slotfill measurement (research only).

Each oracle must discriminate: the parent (defective) source fails it and
the known one-line fix passes it, and no target carries a docstring that
could guide the search.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

RUN_HISTORY = (
    Path(__file__).resolve().parents[1] / "research" / "slotfill" / "run_history.py"
)

# The known fix line per instance, as (defective, fixed) exact substrings.
KNOWN_FIXES = {
    "ignored-case-da4714e": (
        "return any(part in IGNORED_DIRS for part in relative.parts)",
        "return any(part.casefold() in {n.casefold() for n in IGNORED_DIRS} "
        "for part in relative.parts)",
    ),
    "hunks-check-d1a4ddb": ("check=False", "check=True"),
    "snapshot-name-a9c96a9": (
        '"snapshot_path": str(root),',
        '"snapshot_name": root.name,',
    ),
    "hunks-patch-4759e9f": (
        '"log", "--no-merges", "-U0"',
        '"log", "--no-merges", "-p", "-U0"',
    ),
    "jsonl-newline-6f769b7": ('+ "\\\\n")', '+ "\\n")'),
    "candidate-cap-98d882f": (
        "limit = max(1, min(int(limit), 100))",
        "limit = max(1, min(int(limit), 500))",
    ),
    "extension-case-5b1e9e4": (
        "return name.endswith(extensions) and not path.is_symlink()",
        "return path.suffix.lower() in {ext.lower() for ext in extensions} "
        "and not path.is_symlink()",
    ),
    "sensitive-patch-c76b64c": (
        "return Path(header_path).name.lower() in SENSITIVE_NAMES or "
        "Path(header_path).name.lower().startswith('.env.')",
        "return _is_sensitive(Path(header_path))",
    ),
    "origin-credentials-41742f6": (
        "return {'origin_url': origin}",
        "return {'origin_url': safe_origin(origin)}",
    ),
    "origin-query-7c95611": (
        "return urlunsplit((parsed.scheme, host, parsed.path, "
        "parsed.query, parsed.fragment))",
        "return urlunsplit((parsed.scheme, host, parsed.path, '', ''))",
    ),
    "ssrf-port-c1132dc": (
        "port = parsed.port or expected_port",
        "port = expected_port if parsed.port is None else parsed.port",
    ),
    "ollama-url-12958b3": (
        "return (value or 'http://localhost:11434').rstrip('/')",
        "return validate_provider_base_url("
        "value or 'http://localhost:11434', label='Ollama')",
    ),
    "rea-descendant-fa7bb5f": (
        "if process.poll() is None and (exceeded.is_set() or timed_out):",
        "if exceeded.is_set() or timed_out:",
    ),
    "knowledge-sensitive-ac7da5f": (
        "if any(part in EXCLUDED_PARTS for part in rel_parts):",
        (
            "if any(part in EXCLUDED_PARTS for part in rel_parts) "
            "or _is_ignored(policy_path) or _is_sensitive(policy_path):"
        ),
    ),
    "command-allowlist-114c105": (
        "if not any(tuple(argv[: len(prefix)]) == prefix for prefix in allowed):",
        "if tuple(argv) not in allowed:",
    ),
    "rea-query-e4eb0fb": (
        "argv_tail.append(query.strip())",
        "argv_tail.append(_validated_query(command, query))",
    ),
    "deleted-path-3cf2d07": (
        "                pass\n",
        "                path = old_path\n",
    ),
    "brace-slot-ce6a781": (
        "if not part.startswith('{')",
        "if part not in _SLOT_PARTS",
    ),
    "revalidate-journal-e7d16e4": (
        "if _git_head(root) != initial_head or "
        "_tracked_status(root) != before_status:",
        "if _git_head(root) != initial_head or "
        "_tracked_status(root) != before_status or "
        "_target_state_snapshot(root, targets) != baseline_target_state:",
    ),
    "exact-applied-state-9bb2be4": (
        "if status.returncode != 0 or not status.stdout.strip():",
        "if status.returncode != 0 or not status.stdout.strip() or "
        "staged.returncode != 0 or staged.stdout.strip() or "
        "changed.returncode != 0 or "
        "actual_targets != sorted(set(targets)):",
    ),
    "retain-deleted-hunks-ff1f2c0": (
        "path = line[6:] if line.startswith('+++ b/') else None",
        "path = line[6:] if line.startswith('+++ b/') else "
        "path if line == '+++ /dev/null' else None",
    ),
    "audit-lock-fsync-39c5ef6": (
        "    pass\n",
        "    _fsync_directory(metadata)\n",
    ),
    "recheck-journal-e4744d6": (
        "if _git_head(root) != initial_head or "
        "_tracked_status(root) != before_status:",
        "if _git_head(root) != initial_head or "
        "_tracked_status(root) != before_status or "
        "_target_state_snapshot(root, targets) != baseline_target_state:",
    ),
    "guard-waits-502ba2f": (
        "            pass\n",
        "            if guard_waits > max_guard_waits: break\n",
    ),
}


def _load():
    spec = importlib.util.spec_from_file_location("slotfill_run_history", RUN_HISTORY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _oracle_passes(tmp_path: Path, instance, source: str) -> bool:
    # Separate directory per call: reusing one directory let a stale
    # __pycache__ entry (same-second mtime) shadow the rewritten module,
    # which made this gate flaky under the full suite / CI.
    _oracle_passes.calls = getattr(_oracle_passes, "calls", 0) + 1
    workdir = tmp_path / f"oracle-{_oracle_passes.calls}"
    workdir.mkdir()
    (workdir / f"{instance.module_name}.py").write_text(source, encoding="utf-8")
    (workdir / "test_oracle.py").write_text(instance.test_source, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "test_oracle.py"],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        print(proc.stdout[-2000:], proc.stderr[-500:])
    return proc.returncode == 0


@pytest.mark.parametrize("index", range(24))
def test_history_oracle_discriminates_without_docstring(tmp_path, index):
    instance, target_file = _load().INSTANCES[index]
    assert '"""' not in instance.source  # no docstring guidance
    files = [target_file] if isinstance(target_file, str) else target_file
    assert files and all(f.endswith(".py") for f in files)
    defective, fixed = KNOWN_FIXES[instance.instance_id]
    assert defective in instance.source
    assert not _oracle_passes(tmp_path, instance, instance.source)
    fixed_source = instance.source.replace(defective, fixed)
    assert _oracle_passes(tmp_path, instance, fixed_source)
