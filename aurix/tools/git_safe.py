"""Hardened Git invocation: repository config must not execute commands.

A workspace may arrive as a plain directory copy (zip, synced folder) with a
poisoned ``.git/config``: ``core.fsmonitor``, ``core.hooksPath``, clean/smudge
filter drivers, diff textconv drivers and merge drivers are all command-valued
settings that ordinary ``git status``/``git diff``/``git worktree add`` would
run. Read-only inspection must therefore pin the known command-valued keys and
neutralize every repository-defined driver by name (driver names are chosen by
the repository, so they are enumerated from ``git config --list`` first).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

# Command-valued or execution-adjacent keys pinned for every Git call.
_PINNED_CONFIG = (
    "core.fsmonitor=false",
    "core.hooksPath=",
    "core.pager=cat",
    "core.untrackedCache=false",
    "core.sshCommand=",
    "core.gitProxy=",
    "core.askPass=",
    "credential.helper=",
    "diff.external=",
    "merge.default=keep",
    "protocol.ext.allow=never",
    "alias.status=",
    "alias.diff=",
    "alias.apply=",
    "alias.worktree=",
    "alias.rev-parse=",
    "alias.ls-files=",
    "alias.config=",
)

_DRIVER_KEY = re.compile(
    r"^(filter|diff|merge)\.([A-Za-z0-9][A-Za-z0-9._-]*)\."
    r"(clean|smudge|process|textconv|command|driver)$",
    re.IGNORECASE,
)
_SAFE_DRIVER_VALUE = {
    "clean": "cat",
    "smudge": "cat",
    "process": "",
    "textconv": "cat",
    "command": "",
    "driver": "false",
}


def git_environment() -> dict[str, str]:
    """Inherit the operator environment minus Git redirection variables.

    ``GIT_DIR``/``GIT_WORK_TREE``/``GIT_CONFIG_*``/``GIT_EXTERNAL_DIFF`` and
    friends could silently point Git at another repository or inject config;
    they are never needed for workspace-scoped calls.
    """
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def resolve_git_executable(workspace: Path) -> str:
    """Resolve git on PATH, refusing a binary planted inside the workspace."""
    executable = shutil.which("git")
    if executable is None:
        raise FileNotFoundError("Git executable not found on PATH")
    # Do not resolve symlinks for execution: git is a multicall binary and
    # argv[0] must stay "git"-named. Containment is checked on both the
    # PATH location and its resolved target.
    root = Path(workspace).expanduser().resolve()
    for candidate in {Path(executable).absolute(), Path(executable).resolve()}:
        if candidate == root or root in candidate.parents:
            raise PermissionError("Refusing to execute a Git binary inside the workspace")
    return executable


def _driver_overrides(executable: str, workspace: Path, env: dict[str, str]) -> list[str]:
    """Enumerate repository-defined filter/diff/merge drivers and defuse them."""
    try:
        listing = subprocess.run(
            [executable, "-C", str(workspace), "config", "--null", "--name-only", "--list"],
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    overrides: list[str] = []
    seen: set[str] = set()
    for key in listing.stdout.split("\0"):
        match = _DRIVER_KEY.match(key.strip())
        if not match:
            continue
        section, name, attribute = match.groups()
        section, attribute = section.lower(), attribute.lower()
        override = f"{section}.{name}.{attribute}={_SAFE_DRIVER_VALUE[attribute]}"
        if override not in seen:
            seen.add(override)
            overrides.extend(["-c", override])
    return overrides


def hardened_git_argv(workspace: Path, args: Sequence[str]) -> tuple[list[str], dict[str, str]]:
    """Build a Git argv + environment that repo config cannot weaponize."""
    root = Path(workspace).expanduser().resolve()
    executable = resolve_git_executable(root)
    env = git_environment()
    argv = [executable, "-C", str(root)]
    for pinned in _PINNED_CONFIG:
        argv.extend(["-c", pinned])
    argv.extend(_driver_overrides(executable, root, env))
    argv.extend(args)
    return argv, env


def run_git(
    workspace: Path,
    args: Sequence[str],
    *,
    patch: str | None = None,
    timeout_seconds: int = 15,
) -> subprocess.CompletedProcess[str]:
    argv, env = hardened_git_argv(workspace, args)
    return subprocess.run(
        argv,
        cwd=Path(workspace).expanduser().resolve(),
        input=patch,
        shell=False,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=max(1, min(int(timeout_seconds), 60)),
        check=False,
        env=env,
    )
