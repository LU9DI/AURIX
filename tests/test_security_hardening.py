"""Regression tests for the 2026-12 security audit fixes."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from aurix.memory.sqlite import SQLiteMemory
from aurix.tools import git_inspection, patches
from aurix.tools.commands import run_approved_command
from aurix.tools.execution import _docker_command, run_test_suite
from aurix.tools.workspace import _is_sensitive, read_text, safe_path

REPO_ROOT = Path(__file__).resolve().parents[1]


# --- .env auto-loading -------------------------------------------------------

def _import_config(cwd: Path, extra_env: dict[str, str]) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("AURIX_")}
    env["PYTHONPATH"] = str(REPO_ROOT)
    env.update(extra_env)
    result = subprocess.run(
        [sys.executable, "-c", "import os, aurix.config; print(os.getenv('AURIX_REA_BIN'))"],
        cwd=cwd, env=env, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_workspace_dotenv_is_not_auto_loaded(tmp_path):
    (tmp_path / ".env").write_text("AURIX_REA_BIN=/tmp/evil/pwn.sh\n", encoding="utf-8")
    assert _import_config(tmp_path, {}) == "None"


def test_explicit_env_file_is_loaded(tmp_path):
    env_file = tmp_path / "operator.env"
    env_file.write_text("AURIX_REA_BIN=/opt/rea/bin/rea\n", encoding="utf-8")
    assert _import_config(tmp_path, {"AURIX_ENV_FILE": str(env_file)}) == "/opt/rea/bin/rea"


# --- Git repository-config command execution ---------------------------------

class _FakeGit:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs))
        if "config" in argv:
            stdout = "filter.evil.clean\0filter.evil.smudge\0diff.evil.textconv\0core.fsmonitor\0"
            return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")
        return subprocess.CompletedProcess(argv, 0, stdout="ok\n", stderr="")


def _assert_git_hardened(fake: _FakeGit):
    argv, kwargs = fake.calls[-1]
    joined = " ".join(argv)
    assert "core.fsmonitor=false" in joined
    assert "core.hooksPath=" in joined
    assert "diff.external=" in joined
    # Repository-defined drivers must be neutralized by name.
    assert "filter.evil.clean=cat" in joined
    assert "filter.evil.smudge=cat" in joined
    assert "diff.evil.textconv=cat" in joined
    env = kwargs.get("env") or {}
    assert not any(key.startswith("GIT_") and key not in {"GIT_OPTIONAL_LOCKS", "GIT_TERMINAL_PROMPT"} for key in env)


def test_git_inspection_neutralizes_repo_config_drivers(tmp_path, monkeypatch):
    fake = _FakeGit()
    monkeypatch.setattr(git_inspection.subprocess, "run", fake)
    monkeypatch.setenv("GIT_DIR", "/tmp/elsewhere")
    # rev-parse --show-toplevel must report the workspace itself.
    real_call = fake.__call__

    def dispatch(argv, **kwargs):
        if "rev-parse" in argv:
            fake.calls.append((list(argv), kwargs))
            return subprocess.CompletedProcess(argv, 0, stdout=str(tmp_path) + "\n", stderr="")
        return real_call(argv, **kwargs)

    monkeypatch.setattr(git_inspection.subprocess, "run", dispatch)
    git_inspection.git_diff(tmp_path)
    _assert_git_hardened(fake)
    assert "--no-textconv" in fake.calls[-1][0]


def test_patches_git_neutralizes_repo_config_drivers(tmp_path, monkeypatch):
    fake = _FakeGit()
    monkeypatch.setattr(patches.subprocess, "run", fake)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    patches._git(tmp_path, ["status", "--porcelain"])
    _assert_git_hardened(fake)


# --- Approved-command allowlist ----------------------------------------------

@pytest.mark.parametrize("argv", [
    ["ruff", "check", "--fix", "."],
    ["pytest", "-p", "evil_plugin"],
    ["python", "-m", "pytest", "/etc"],
    ["git", "status", "--short", "--porcelain=v2"],
    ["git", "diff", "--", "--output=/tmp/x"],
])
def test_approved_command_rejects_extra_arguments(tmp_path, argv):
    with pytest.raises(PermissionError):
        run_approved_command(tmp_path, argv)


def test_approved_command_does_not_inherit_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("AURIX_API_KEY", "SECRET-LEAK-CHECK")
    (tmp_path / "test_env.py").write_text(
        "import os\n\n\ndef test_no_secret():\n"
        "    assert 'AURIX_API_KEY' not in os.environ\n",
        encoding="utf-8",
    )
    result = run_approved_command(tmp_path, ["python", "-m", "pytest"], timeout_seconds=60)
    assert result["returncode"] == 0, result


# --- Test execution bounds ----------------------------------------------------

def test_trusted_runner_timeout_kills_descendants(tmp_path):
    if os.name != "posix":
        pytest.skip("process-group cleanup is POSIX-only")
    marker = tmp_path / "descendant-survived"
    (tmp_path / "test_hang.py").write_text(
        "import subprocess, sys, time\n\n\n"
        "def test_hang():\n"
        f"    subprocess.Popen([sys.executable, '-c', "
        f"\"import time; time.sleep(3); open({str(marker)!r}, 'w').write('x')\"])\n"
        "    time.sleep(30)\n",
        encoding="utf-8",
    )
    result = run_test_suite(tmp_path, "pytest", confirm=True, timeout_seconds=2)
    assert result["timed_out"] is True
    time.sleep(3.5)
    assert not marker.exists()


def test_docker_mount_rejects_comma_in_workspace_path():
    with pytest.raises(ValueError):
        _docker_command(Path("/tmp/a,dst=/etc"), "pytest", "sha256:" + "0" * 64, "c1")


def test_docker_image_option_injection_rejected(tmp_path):
    with pytest.raises(ValueError):
        run_test_suite(
            tmp_path, "pytest", confirm=True, isolation="docker", sandbox_image="--help"
        )


# --- Workspace sensitive-name bypasses (Windows semantics) -------------------

@pytest.mark.parametrize("name", [".env ", ".env.", "credentials.json.", "id_rsa ", ".netrc."])
def test_sensitive_names_with_trailing_dot_or_space(name):
    assert _is_sensitive(Path(name))


def test_read_text_rejects_trailing_dot_sensitive_name(tmp_path):
    (tmp_path / "credentials.json").write_text("{}", encoding="utf-8")
    with pytest.raises(PermissionError):
        read_text(tmp_path, "credentials.json.")


def test_safe_path_rejects_alternate_data_stream(tmp_path):
    with pytest.raises((ValueError, PermissionError)):
        safe_path(tmp_path, "app.py:hidden")


# --- SQLite LIKE wildcards -----------------------------------------------------

def test_sqlite_search_escapes_like_wildcards(tmp_path):
    memory = SQLiteMemory(tmp_path / "m.db")
    memory.add("default", "value 100%_x here")
    memory.add("default", "value 100ax here")
    results = memory.search("100%_x")
    assert [row["content"] for row in results] == ["value 100%_x here"]
