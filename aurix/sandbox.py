"""OS-level sandbox for agent tool execution (worktree != sandbox).

A git worktree isolates *files you can see*; it does not isolate a
process. This module is the execution boundary for autonomous tool
calls: argv-only execution (never a shell), a jail working directory,
a scrubbed environment (no inherited secrets), POSIX resource limits
(CPU, address space, file size, open files, processes), a hard
wall-clock timeout that kills the whole process group, capped output,
network-namespace isolation via ``unshare -rn`` and, when required,
filesystem isolation via bubblewrap (``bwrap``): only system trees
(read-only) and the jail (bound at ``/workspace``) are visible, so
absolute paths outside the jail neither read nor write host files.

Honest limits, fail-closed:
- Network isolation is only claimed when ``unshare`` actually works
  on this host (probed, not assumed). With
  ``require_network_isolation=True`` and no working ``unshare`` the
  command is refused before it runs -- never run unisolated while
  claiming isolation.
- Resource limits need POSIX ``resource``; on a platform without it,
  ``require_limits=True`` (default) refuses to run.
- This is process isolation, not a VM/container boundary: a kernel
  exploit or a setuid binary on PATH is out of scope. Executables are
  allowlisted by basename for that reason.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional, Sequence

try:  # POSIX only; absence is handled fail-closed below.
    import resource
except ImportError:  # pragma: no cover - non-POSIX
    resource = None  # type: ignore[assignment]

# Environment keys that may pass into the sandbox. Everything else --
# tokens, cloud credentials, agent state -- is dropped by construction.
_ENV_ALLOWLIST = ("PATH", "LANG", "LC_ALL", "TZ", "SYSTEMROOT", "WINDIR")
_SECRET_MARKERS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "API_KEY",
                   "APIKEY", "CREDENTIAL", "COOKIE", "PRIVATE_KEY",
                   "AUTHORIZATION", "SESSION")


@dataclass(frozen=True)
class SandboxPolicy:
    """Hard caps for one sandboxed command."""

    allowed_executables: frozenset = frozenset({"python3", "python"})
    timeout_seconds: float = 10.0
    cpu_seconds: int = 5
    memory_bytes: int = 512 * 1024 * 1024
    max_file_bytes: int = 16 * 1024 * 1024
    max_open_files: int = 64
    max_processes: int = 32
    max_output_chars: int = 20000
    require_network_isolation: bool = False
    require_filesystem_isolation: bool = False
    require_limits: bool = True

    def __post_init__(self) -> None:
        if not self.allowed_executables:
            raise ValueError("allowed_executables must not be empty")
        if not 0 < float(self.timeout_seconds) <= 600:
            raise ValueError("timeout_seconds must be in (0, 600]")
        if not 1 <= int(self.cpu_seconds) <= 600:
            raise ValueError("cpu_seconds must be in [1, 600]")
        if int(self.memory_bytes) < 16 * 1024 * 1024:
            raise ValueError("memory_bytes too small")
        if int(self.max_output_chars) < 100:
            raise ValueError("max_output_chars too small")


@dataclass(frozen=True)
class SandboxResult:
    ok: bool
    returncode: Optional[int]
    stdout: str = ""
    stderr: str = ""
    reason: str = ""
    timed_out: bool = False
    network_isolated: bool = False
    filesystem_isolated: bool = False
    limits_applied: bool = False
    elapsed_seconds: float = 0.0
    output_truncated: bool = False


def scrubbed_env(extra: Optional[Mapping[str, str]] = None,
                 base: Optional[Mapping[str, str]] = None) -> dict:
    """Allowlisted environment; secret-shaped keys never pass."""
    source = os.environ if base is None else base
    env = {k: source[k] for k in _ENV_ALLOWLIST if k in source}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    for key, value in (extra or {}).items():
        upper = str(key).upper()
        if any(marker in upper for marker in _SECRET_MARKERS):
            raise ValueError(f"secret-shaped env key refused: {key}")
        env[str(key)] = str(value)
    return env


def resolve_in_jail(jail: str | Path, relative: str) -> Path:
    """Resolve ``relative`` inside ``jail``; escape attempts refuse."""
    root = Path(jail).resolve()
    if not relative or "\x00" in relative:
        raise ValueError("empty or invalid path")
    candidate = (root / relative).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("path escapes sandbox jail")
    return candidate


_network_probe_cache: Optional[bool] = None


def network_isolation_available() -> bool:
    """Probe (once) whether ``unshare -rn`` really works here."""
    global _network_probe_cache
    if _network_probe_cache is not None:
        return _network_probe_cache
    unshare = shutil.which("unshare")
    if not unshare:
        _network_probe_cache = False
        return False
    try:
        probe = subprocess.run(
            [unshare, "-rn", "true"], capture_output=True, timeout=5,
            env=scrubbed_env(), check=False)
        _network_probe_cache = probe.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        _network_probe_cache = False
    return _network_probe_cache


_fs_probe_cache: Optional[bool] = None


def filesystem_isolation_available() -> bool:
    """Probe (once) whether bubblewrap can really isolate here."""
    global _fs_probe_cache
    if _fs_probe_cache is not None:
        return _fs_probe_cache
    if not shutil.which("bwrap"):
        _fs_probe_cache = False
        return False
    # Probe the real execution path (this interpreter, default
    # limits, jail bind), not just bwrap's presence: a host where
    # bwrap starts but the interpreter cannot run inside must be
    # reported unavailable so callers fail closed / recover.
    jail = Path(tempfile.mkdtemp(prefix="aurix-sandbox-probe-"))
    try:
        policy = SandboxPolicy()
        probe = subprocess.run(
            _bwrap_command(
                sys.executable,
                [sys.executable, "-c", "print('aurix-fs-ok')"],
                jail, policy),
            capture_output=True, text=True, timeout=10,
            env=scrubbed_env(), check=False,
            preexec_fn=_limit_setter(policy, skip_nproc=True)
            if os.name == "posix" else None)
        _fs_probe_cache = (probe.returncode == 0
                           and probe.stdout.strip() == "aurix-fs-ok")
    except (OSError, subprocess.TimeoutExpired):
        _fs_probe_cache = False
    finally:
        shutil.rmtree(jail, ignore_errors=True)
    return _fs_probe_cache


def _bwrap_command(resolved: str, args: list, jail_path: Path,
                   policy: SandboxPolicy) -> list:
    """Bubblewrap argv: system read-only, jail at /workspace, no net.

    The executable's own tree is bound read-only when it lives
    outside the system trees (e.g. a hosted toolcache); the host
    home/workspace is never bound, so outside paths do not exist
    inside. ``--unshare-all`` also drops the network namespace.
    """
    cmd = [shutil.which("bwrap"), "--die-with-parent",
           "--unshare-all"]
    bound = []
    for tree in ("/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc"):
        if Path(tree).exists():
            cmd += ["--ro-bind", tree, tree]
            bound.append(tree)
    exe = str(Path(resolved).resolve())
    if not any(exe == t or exe.startswith(t + "/") for t in bound):
        prefix = str(Path(exe).parents[1]) \
            if len(Path(exe).parents) > 1 else "/"
        cmd += ["--ro-bind", prefix, prefix]
    cmd += ["--tmpfs", "/tmp", "--dev", "/dev",
            "--tmpfs", "/proc",
            "--bind", str(jail_path), "/workspace",
            "--chdir", "/workspace"]
    prlimit = shutil.which("prlimit")
    if prlimit:
        # RLIMIT_NPROC must be applied *inside* the user namespace:
        # applied to the bwrap wrapper it counts every host process
        # of the real uid and bwrap cannot fork its pid 1.
        cmd += [prlimit, f"--nproc={int(policy.max_processes)}", "--"]
    cmd += [exe, *args[1:]]
    return cmd


def _limit_setter(policy: SandboxPolicy, *, skip_nproc: bool = False):
    def apply() -> None:  # runs in the child, pre-exec
        os.setsid()
        if resource is None:
            return
        limits = [
            (resource.RLIMIT_CPU, int(policy.cpu_seconds)),
            (resource.RLIMIT_AS, int(policy.memory_bytes)),
            (resource.RLIMIT_FSIZE, int(policy.max_file_bytes)),
            (resource.RLIMIT_NOFILE, int(policy.max_open_files)),
        ]
        if hasattr(resource, "RLIMIT_NPROC") and not skip_nproc:
            limits.append((resource.RLIMIT_NPROC,
                           int(policy.max_processes)))
        for kind, value in limits:
            try:
                resource.setrlimit(kind, (value, value))
            except (ValueError, OSError):
                pass
    return apply


def run_sandboxed(argv: Sequence[str], *,
                  policy: Optional[SandboxPolicy] = None,
                  jail: Optional[str | Path] = None,
                  env_extra: Optional[Mapping[str, str]] = None,
                  ) -> SandboxResult:
    """Run one allowlisted argv command inside the sandbox.

    Never uses a shell. Refusals (not allowlisted, isolation required
    but unavailable, limits required but unavailable, jail escape)
    return ``ok=False`` with a stable ``reason`` and execute nothing.
    """
    policy = policy or SandboxPolicy()
    started = time.monotonic()

    def refused(reason: str) -> SandboxResult:
        return SandboxResult(False, None, reason=reason,
                             elapsed_seconds=time.monotonic() - started)

    if isinstance(argv, (str, bytes)) or not argv:
        return refused("argv_must_be_nonempty_list")
    args = [str(a) for a in argv]
    if any("\x00" in a for a in args):
        return refused("argv_contains_nul")
    executable = Path(args[0]).name
    if executable not in policy.allowed_executables:
        return refused(f"executable_not_allowlisted:{executable}")
    resolved = shutil.which(args[0]) if "/" not in args[0] else args[0]
    if not resolved or not Path(resolved).exists():
        return refused("executable_not_found")
    if policy.require_limits and resource is None:
        return refused("resource_limits_unavailable")
    fs_isolated = filesystem_isolation_available()
    if policy.require_filesystem_isolation and not fs_isolated:
        # Fail-closed: never run with host filesystem visible while
        # claiming jail isolation (cwd alone does not isolate).
        # Checked before the network probe: on hosts where AppArmor
        # blocks unprivileged user namespaces both probes fail, and
        # the filesystem refusal is the honest, stronger reason.
        return refused("filesystem_isolation_unavailable")
    # Bubblewrap --unshare-all drops the network namespace too, so
    # a required+available filesystem isolation satisfies a network
    # requirement even where the standalone `unshare -rn` probe is
    # blocked (e.g. GitHub Actions runners).
    fs_will_isolate = bool(fs_isolated and (
        policy.require_filesystem_isolation
        or policy.require_network_isolation))
    isolated = fs_will_isolate or network_isolation_available()
    if policy.require_network_isolation and not isolated:
        return refused("network_isolation_unavailable")
    try:
        env = scrubbed_env(env_extra)
    except ValueError as exc:
        return refused(str(exc))

    own_jail = jail is None
    jail_path = Path(tempfile.mkdtemp(prefix="aurix-sandbox-")) \
        if own_jail else Path(jail)
    try:
        jail_path.mkdir(parents=True, exist_ok=True)
        if fs_will_isolate:
            command = _bwrap_command(resolved, args, jail_path, policy)
            isolated = True  # --unshare-all drops the network too
        else:
            command = [resolved, *args[1:]]
            if isolated:
                command = [shutil.which("unshare"), "-rn", *command]
        try:
            proc = subprocess.Popen(
                command, cwd=str(jail_path), env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True,
                preexec_fn=_limit_setter(
                    policy,
                    skip_nproc=fs_will_isolate)
                if os.name == "posix" else None)
        except OSError as exc:
            return refused(f"spawn_failed:{type(exc).__name__}")
        timed_out = False
        try:
            stdout, stderr = proc.communicate(
                timeout=float(policy.timeout_seconds))
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                proc.kill()
            stdout, stderr = proc.communicate()
        cap = int(policy.max_output_chars)
        truncated = len(stdout) > cap or len(stderr) > cap
        return SandboxResult(
            ok=proc.returncode == 0 and not timed_out,
            returncode=proc.returncode,
            stdout=stdout[:cap], stderr=stderr[:cap],
            reason="timeout" if timed_out else
            ("" if proc.returncode == 0 else "nonzero_exit"),
            timed_out=timed_out,
            network_isolated=isolated,
            filesystem_isolated=fs_will_isolate,
            limits_applied=resource is not None,
            elapsed_seconds=time.monotonic() - started,
            output_truncated=truncated)
    finally:
        if own_jail:
            shutil.rmtree(jail_path, ignore_errors=True)


@dataclass
class SandboxTool:
    """Agent-loop shaped adapter: arguments -> SandboxResult dict."""

    policy: SandboxPolicy = field(default_factory=SandboxPolicy)
    jail: Optional[str] = None
    calls: int = 0
    refusals: int = 0

    def __call__(self, arguments: Mapping, context=None) -> dict:
        argv = arguments.get("argv") if isinstance(arguments, Mapping) \
            else None
        if not isinstance(argv, (list, tuple)):
            self.refusals += 1
            return {"ok": False, "content": "",
                    "reason": "argv_must_be_list"}
        self.calls += 1
        result = run_sandboxed([str(a) for a in argv],
                               policy=self.policy, jail=self.jail)
        if not result.ok and result.returncode is None:
            self.refusals += 1
        content = result.stdout
        if result.stderr:
            content = (content + "\n[stderr]\n" + result.stderr).strip()
        return {"ok": result.ok, "content": content,
                "reason": result.reason,
                "network_isolated": result.network_isolated,
                "limits_applied": result.limits_applied}
