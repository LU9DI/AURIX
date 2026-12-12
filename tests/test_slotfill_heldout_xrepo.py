"""Gate for held-out round 8 (AEGIS pool, research only).

Each oracle must discriminate: the parent (defective) source fails it and
the known fix passes it, and no target carries a docstring that could
guide the search. Selection rule and frozen-generator hash are declared
in research/slotfill/run_heldout_xrepo.py before measuring.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

RUN_XREPO = (
    Path(__file__).resolve().parents[1]
    / "research"
    / "slotfill"
    / "run_heldout_xrepo.py"
)

KNOWN_FIXES = {
    "aegis-query-mask-6d00c6a": (
        "    if len(query) != reference.query_bytes:\n"
        "        raise PirRpcProtocolError(\"query has an invalid size\")\n",
        "    try:\n"
        "        reference.validate_query_mask(query)\n"
        "    except ValueError as exc:\n"
        "        raise PirRpcProtocolError(\"query mask is malformed\") from exc\n",
    ),
    "aegis-revoked-certify-f273c51": (
        "    pass\n",
        "    if relay_id in revoked_relay_ids:\n"
        "        raise ValueError(\n"
        "            \"certification of revoked relay refused by authority\")\n",
    ),
    "aegis-onion-key-0f7008e": (
        "    if not isinstance(onion_public_key, bytes) or len(onion_public_key) != 32:\n"
        "        raise ValueError(\"relay onion public key must contain exactly 32 bytes\")\n",
        "    _validate_public_key(onion_public_key, \"relay onion public key\")\n",
    ),
    "aegis-checkpoint-recursion-168aa72": (
        "except (UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:",
        "except (UnicodeError, json.JSONDecodeError, TypeError, ValueError, "
        "RecursionError) as exc:",
    ),
    "aegis-duplicate-fields-d08a7a9": (
        'payload = json.loads(raw.decode("ascii"))',
        'payload = json.loads(raw.decode("ascii"), object_pairs_hook=strict_object)',
    ),
    "aegis-identity-key-0544017": (
        "    if not isinstance(identity_public_key, bytes) or len(identity_public_key) != 32:\n"
        "        raise ValueError(\"relay identity public key must contain exactly 32 bytes\")\n",
        "    _validate_ed25519_public_key(identity_public_key, \"relay identity public key\")\n",
    ),
    "aegis-endpoint-alias-a13c7d4": (
        "if (a.host, a.port) == (b.host, b.port):",
        "if _canonical_endpoint_address(a) == _canonical_endpoint_address(b):",
    ),
}


def _load():
    spec = importlib.util.spec_from_file_location("slotfill_run_xrepo", RUN_XREPO)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _oracle_passes(tmp_path: Path, instance, source: str) -> bool:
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


@pytest.mark.parametrize("index", range(7))
def test_xrepo_oracle_discriminates_without_docstring(tmp_path, index):
    module = _load()
    instance = (module.INSTANCES + module.INSTANCES_R9 + module.INSTANCES_R10 + module.INSTANCES_R11)[index]
    assert '"""' not in instance.source  # no docstring guidance
    defective, fixed = KNOWN_FIXES[instance.instance_id]
    assert defective in instance.source
    assert not _oracle_passes(tmp_path, instance, instance.source)
    fixed_source = instance.source.replace(defective, fixed)
    assert _oracle_passes(tmp_path, instance, fixed_source)
