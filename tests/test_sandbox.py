import os
import sys

import pytest

from aurix.sandbox import (
    SandboxPolicy,
    network_isolation_available,
    resolve_in_jail,
    run_sandboxed,
    scrubbed_env,
)

PY = os.path.basename(sys.executable) or "python3"
POLICY = SandboxPolicy(allowed_executables=frozenset({PY, "python3"}))


def test_runs_allowlisted_argv_without_shell():
    result = run_sandboxed([sys.executable, "-c", "print(6*7)"],
                           policy=POLICY)
    assert result.ok and result.stdout.strip() == "42"
    assert result.limits_applied or os.name != "posix"


def test_refuses_non_allowlisted_and_shell_string():
    assert run_sandboxed(["curl", "https://example.invalid"],
                         policy=POLICY).reason.startswith(
                             "executable_not_allowlisted")
    assert not run_sandboxed("python3 -c pass", policy=POLICY).ok


def test_env_is_scrubbed_of_secrets(monkeypatch):
    monkeypatch.setenv("AURIX_TEST_TOKEN", "should-not-leak")
    result = run_sandboxed(
        [sys.executable, "-c",
         "import os; print(os.environ.get('AURIX_TEST_TOKEN'))"],
        policy=POLICY)
    assert result.ok and result.stdout.strip() == "None"
    with pytest.raises(ValueError):
        scrubbed_env({"MY_API_KEY": "x"})


def test_timeout_kills_process():
    policy = SandboxPolicy(
        allowed_executables=POLICY.allowed_executables,
        timeout_seconds=0.5, cpu_seconds=5)
    result = run_sandboxed(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        policy=policy)
    assert result.timed_out and not result.ok


def test_jail_escape_refused(tmp_path):
    with pytest.raises(ValueError):
        resolve_in_jail(tmp_path, "../outside.txt")
    inside = resolve_in_jail(tmp_path, "sub/file.txt")
    assert str(inside).startswith(str(tmp_path.resolve()))


def test_network_isolation_claim_is_probed_not_assumed():
    policy = SandboxPolicy(
        allowed_executables=POLICY.allowed_executables,
        require_network_isolation=True)
    result = run_sandboxed([sys.executable, "-c", "print('ok')"],
                           policy=policy)
    if network_isolation_available():
        assert result.ok and result.network_isolated
    else:
        # Fail-closed: refused, never run while claiming isolation.
        assert not result.ok
        assert result.reason == "network_isolation_unavailable"
