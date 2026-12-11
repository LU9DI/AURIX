import shutil
import sys
from pathlib import Path

from aurix.tools.execution import _safe_environment, run_bounded_tail
from aurix.tools.git_safe import hardened_git_argv

# Exact argv allowlist. Prefix matching is not sufficient: ``ruff check
# --fix`` writes files, ``pytest -p <plugin>`` loads arbitrary code, and
# ``pytest <path>`` runs tests outside the workspace.
DEFAULT_ALLOWED = {
    ("pytest",),
    ("python", "-m", "pytest"),
    ("ruff", "check"),
    ("git", "status", "--short"),
    ("git", "diff", "--"),
}


def _resolve_executable(name: str, workspace: Path) -> str:
    if name == "python":
        return sys.executable
    executable = shutil.which(name)
    if executable is None:
        raise FileNotFoundError(f"Executable not found on PATH: {name}")
    root = workspace.resolve()
    for candidate in {Path(executable).absolute(), Path(executable).resolve()}:
        if candidate == root or root in candidate.parents:
            raise PermissionError("Refusing to execute a binary inside the workspace")
    return executable


def run_approved_command(
    workspace: Path,
    argv: list[str],
    *,
    timeout_seconds: int = 60,
    allowed_prefixes: set[tuple[str, ...]] | None = None,
) -> dict[str, object]:
    """Run an exactly allowlisted argv without a shell. This is not a sandbox.

    ``allowed_prefixes`` is retained for API compatibility but entries are
    now matched as complete argv tuples, never as prefixes. The child gets a
    reduced environment (no inherited API keys or PYTHONPATH), bounded
    retained output, and process-group cleanup on timeout.
    """
    if not argv or any(not isinstance(arg, str) or "\x00" in arg for arg in argv):
        raise ValueError("Invalid command")
    allowed = allowed_prefixes if allowed_prefixes is not None else DEFAULT_ALLOWED
    if tuple(argv) not in allowed:
        raise PermissionError(f"Command is not on the allowlist: {argv[0]}")
    timeout_seconds = max(1, min(int(timeout_seconds), 120))
    root = workspace.resolve()
    if argv[0] == "git":
        command, env = hardened_git_argv(root, argv[1:])
        # hardened_git_argv already scrubs GIT_*; still drop ambient secrets.
        env = {**_safe_environment(), **{k: v for k, v in env.items() if k.startswith("GIT_")}}
    else:
        command = [_resolve_executable(argv[0], root), *argv[1:]]
        env = _safe_environment()
    outcome = run_bounded_tail(command, cwd=root, env=env, timeout=timeout_seconds)
    timed_out = bool(outcome["timed_out"])
    return {
        "returncode": None if timed_out else outcome["returncode"],
        "stdout": str(outcome["stdout"])[-12000:],
        "stderr": str(outcome["stderr"])[-12000:],
        "timed_out": timed_out,
    }
