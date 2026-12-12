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


@pytest.mark.parametrize("index", range(6))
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
