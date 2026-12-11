"""Explicitly approved, bounded test execution for trusted workspaces or Docker sandboxes.

The default trusted mode is defense-in-depth only. Docker mode requires a locally
available, operator-selected image and fails closed; it never pulls images or falls
back to host execution. The image must already contain the project's test tools/deps.
"""

from __future__ import annotations

import os
import platform
import re
import signal
import subprocess
import threading
import sys
import time
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

TestSuite = Literal["pytest", "ruff"]
IsolationMode = Literal["trusted", "docker"]
_MAX_OUTPUT_CHARS = 20_000
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,254}$")


def _safe_environment() -> dict[str, str]:
    """Pass only basic runtime variables; drop common credentials and app config."""
    keep = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL"}
    env = {key: value for key, value in os.environ.items() if key.upper() in keep}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PIP_NO_INPUT"] = "1"
    # Honor an explicit operator choice for deterministic/offline pytest runs.
    # By default pytest plugin autoload remains unchanged for project compatibility.
    if os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD") == "1":
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return env


def _docker_command(
    root: Path,
    suite: TestSuite,
    image: str,
    container_name: str,
    test_paths: Sequence[str] | None = None,
) -> list[str]:
    """Build a network-disabled Docker invocation with a read-only workspace mount."""
    if not isinstance(image, str) or not _IMAGE_RE.fullmatch(image) or image.startswith("-"):
        raise ValueError(
            "Invalid Docker image reference; provide a simple operator-controlled image name"
        )
    if ".." in image or any(char.isspace() for char in image):
        raise ValueError("Invalid Docker image reference")
    if "," in str(root) or "\n" in str(root) or "\r" in str(root):
        # --mount is comma-separated; a comma in the path could inject
        # additional mount options (e.g. a second src/dst or rw).
        raise ValueError("Workspace path must not contain commas for Docker isolation")
    command = (
        ["python", "-m", "pytest", "-q", "--", *(test_paths or [])]
        if suite == "pytest"
        else ["python", "-m", "ruff", "check", "."]
    )
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        container_name,
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65532:65532",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=128",
        "--memory=2g",
        "--cpus=2",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=256m",
        "--mount",
        f"type=bind,src={root},dst=/workspace,readonly",
        "--workdir",
        "/workspace",
        "--env",
        "PYTHONDONTWRITEBYTECODE=1",
        "--env",
        "PYTHONIOENCODING=utf-8",
        "--env",
        "HOME=/tmp",
        "--env",
        "TMPDIR=/tmp",
        image,
        *command,
    ]


def _signal_group(process: subprocess.Popen, *, force: bool = False) -> None:
    if os.name == "posix" and isinstance(getattr(process, "pid", None), int):
        try:
            os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)
            return
        except (ProcessLookupError, PermissionError, OSError):
            pass
    try:
        process.kill() if force else process.terminate()
    except (OSError, ProcessLookupError):
        pass


def run_bounded_tail(
    argv: list[str],
    *,
    cwd: Path | None,
    env: dict[str, str],
    timeout: int,
    tail_bytes: int = 64_000,
) -> dict[str, object]:
    """Run a child retaining only bounded output tails.

    ``capture_output=True`` buffers unbounded output in memory before any
    truncation, and ``subprocess.run(timeout=...)`` kills only the direct
    child, leaking descendants. Here both pipes are drained incrementally
    into tail buffers and, on POSIX, the whole process group is signaled on
    timeout (including descendants holding the pipes after the child exits).
    """
    process = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        shell=False,
        start_new_session=(os.name == "posix"),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
    )
    tails: dict[str, bytearray] = {"stdout": bytearray(), "stderr": bytearray()}
    totals = {"stdout": 0, "stderr": 0}

    def drain(name: str, stream) -> None:
        try:
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                totals[name] += len(chunk)
                tail = tails[name]
                tail.extend(chunk)
                if len(tail) > tail_bytes:
                    del tail[: len(tail) - tail_bytes]
        except (OSError, ValueError):
            pass

    threads = [
        threading.Thread(target=drain, args=("stdout", process.stdout), daemon=True),
        threading.Thread(target=drain, args=("stderr", process.stderr), daemon=True),
    ]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + timeout
    timed_out = False
    while process.poll() is None or any(thread.is_alive() for thread in threads):
        if time.monotonic() >= deadline:
            timed_out = True
            break
        time.sleep(0.02)
    if timed_out:
        _signal_group(process)
        grace = time.monotonic() + 1
        while any(thread.is_alive() for thread in threads) and time.monotonic() < grace:
            time.sleep(0.02)
        if process.poll() is None or any(thread.is_alive() for thread in threads):
            _signal_group(process, force=True)
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        _signal_group(process, force=True)
        process.wait()
    for thread in threads:
        thread.join(timeout=2)
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            stream.close()
    return {
        "returncode": process.returncode,
        "stdout": bytes(tails["stdout"]).decode("utf-8", errors="replace"),
        "stderr": bytes(tails["stderr"]).decode("utf-8", errors="replace"),
        "stdout_total": totals["stdout"],
        "stderr_total": totals["stderr"],
        "timed_out": timed_out,
    }



def run_test_suite(
    workspace: Path | str,
    suite: TestSuite = "pytest",
    *,
    confirm: bool = False,
    timeout_seconds: int = 120,
    isolation: IsolationMode = "trusted",
    sandbox_image: str | None = None,
    test_paths: Sequence[str] | None = None,
) -> dict[str, object]:
    """Run fixed test commands after explicit approval.

    ``trusted`` executes on the host and is not a sandbox. ``docker`` uses an
    already-present image, disables networking, drops Linux capabilities, makes
    the container root filesystem read-only, and mounts the workspace read-only.
    This is defense in depth, not a complete VM boundary; use a dedicated daemon
    and operator-reviewed image for hostile code.
    """
    if not confirm:
        raise PermissionError("Explicit confirmation is required to execute tests")
    if suite not in {"pytest", "ruff"}:
        raise ValueError("Unsupported test suite; choose 'pytest' or 'ruff'")
    if test_paths is not None:
        if suite != "pytest" or not isinstance(test_paths, (list, tuple)) or not test_paths:
            raise ValueError("test_paths must be a non-empty list for pytest")
        for item in test_paths:
            if (
                not isinstance(item, str)
                or not item
                or Path(item).is_absolute()
                or item.startswith("-")
                or ".." in Path(item).parts
                or "\\" in item
                or "\x00" in item
            ):
                raise ValueError("Invalid relative test path")
    if isolation not in {"trusted", "docker"}:
        raise ValueError("Unsupported isolation mode; choose 'trusted' or 'docker'")
    root = Path(workspace).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Workspace must be a directory")
    timeout = max(1, min(int(timeout_seconds), 120))
    if isolation == "docker":
        if not sandbox_image:
            raise ValueError(
                "Docker isolation requires an explicit --sandbox-image already available locally"
            )
        if not _IMAGE_RE.fullmatch(sandbox_image) or ".." in sandbox_image:
            raise ValueError(
                "Invalid Docker image reference; provide a simple operator-controlled image name"
            )
        container_name = f"aurix-test-{uuid.uuid4().hex[:16]}"
        # Resolve the operator-provided tag to an immutable local image ID, then run by ID.
        # This avoids a mutable tag being retargeted between inspection and container start.
        # Fail closed: no implicit docker pull, and no fallback to host execution.
        try:
            image_check = subprocess.run(
                ["docker", "image", "inspect", "--format={{.Id}}", sandbox_image],
                env=_safe_environment(),
                shell=False,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=10,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                "Docker CLI is unavailable; sandbox execution refused without host fallback"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                "Timed out checking the local Docker image; sandbox execution refused"
            ) from exc
        image_id = image_check.stdout.strip()
        if image_check.returncode != 0:
            raise RuntimeError(
                "Sandbox image is not available locally; pull/build it manually and retry"
            )
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
            raise RuntimeError(
                "Docker did not return a valid immutable image ID; refusing sandbox execution"
            )
        command = _docker_command(root, suite, image_id, container_name, test_paths)
        security_note = (
            "Docker isolation enabled using the inspected immutable image ID: network disabled, "
            "container root filesystem read-only, "
            "capabilities dropped, resource limits applied, workspace mounted read-only. "
            "Image dependencies must be preinstalled; no image pull or host fallback occurs."
        )
    else:
        container_name = None
        image_id = None
        command = (
            [sys.executable, "-m", "pytest", "-q", "--", *(test_paths or [])]
            if suite == "pytest"
            else [sys.executable, "-m", "ruff", "check", "."]
        )
        security_note = "Trusted workspace only; this runner is not a sandbox."

    if test_paths is not None:
        for relative in test_paths:
            original = root
            for part in Path(relative).parts:
                original = original / part
                if original.is_symlink():
                    raise ValueError("Test path components must not be symlinks")
            candidate = original.resolve(strict=True)
            if root not in candidate.parents or not candidate.is_file():
                raise ValueError("Test path must be an existing regular file inside the workspace")
    started = time.perf_counter()
    try:
        outcome = run_bounded_tail(
            command,
            cwd=root if isolation == "trusted" else None,
            env=_safe_environment(),
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        if isolation == "docker":
            raise RuntimeError(
                "Docker CLI is unavailable; sandbox execution refused without host fallback"
            ) from exc
        raise
    timed_out = bool(outcome["timed_out"])
    if timed_out and isolation == "docker" and container_name:
        # A timed-out Docker client can leave its container running; force-remove it.
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                env=_safe_environment(),
                shell=False,
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    stdout = str(outcome["stdout"])
    stderr = str(outcome["stderr"])
    return {
        "suite": suite,
        "isolation": isolation,
        "sandbox_image": sandbox_image if isolation == "docker" else None,
        "sandbox_image_id": image_id,
        "runtime_fingerprint": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "command": command,
        "returncode": None if timed_out else outcome["returncode"],
        "passed": not timed_out and outcome["returncode"] == 0,
        "timed_out": timed_out,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "stdout": stdout[-_MAX_OUTPUT_CHARS:],
        "stderr": stderr[-_MAX_OUTPUT_CHARS:],
        "output_truncated": timed_out
        or int(outcome["stdout_total"]) > _MAX_OUTPUT_CHARS
        or int(outcome["stderr_total"]) > _MAX_OUTPUT_CHARS,
        "security_note": security_note,
    }
