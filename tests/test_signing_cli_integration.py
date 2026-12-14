"""Integracao opt-in assinatura hibrida: reports + CLI, default intacto."""
import json
import stat
import sys

import pytest

from aurix.orchestrator import TaskResult
from aurix.reports import (
    attach_audit_to_run_report, verify_run_report, write_run_report)
from aurix.signing import (
    generate_hybrid_keypair, hybrid_available, load_hybrid_keypair,
    load_trusted_public_keys, write_new_hybrid_keypair)

pytestmark = pytest.mark.skipif(
    not hybrid_available(), reason="cryptography sem ML-DSA")
RESULT = TaskResult("completed", "ok", 1, [])


def test_signed_write_verify_pinned_unpinned_downgrade_attach(tmp_path):
    kp = generate_hybrid_keypair()
    saved = write_run_report(tmp_path, "run.json", task="t", result=RESULT,
                             provider="Fake", signing_keypair=kp)
    assert saved["integrity_algorithm"] == "sha256+ed25519+mldsa65"
    ok = verify_run_report(tmp_path, "run.json", require_hybrid=True,
                           trusted_public_keys=kp.public_keys())
    assert ok["valid"] and ok["status"] == "valid"
    assert verify_run_report(tmp_path, "run.json")["status"] == "unpinned"
    before = (tmp_path / "run.json").read_bytes()
    with pytest.raises(ValueError, match="downgrade"):
        attach_audit_to_run_report(tmp_path, "run.json", audit_result={})
    assert (tmp_path / "run.json").read_bytes() == before

    write_run_report(tmp_path, "plain.json", task="t", result=RESULT,
                     provider="Fake")
    assert verify_run_report(tmp_path, "plain.json")["valid"]
    down = verify_run_report(tmp_path, "plain.json", require_hybrid=True,
                             trusted_public_keys=kp.public_keys())
    assert down["status"] == "downgrade_rejected" and not down["valid"]


def test_key_files_roundtrip_and_validation(tmp_path):
    key_file = tmp_path / "key.json"
    public = write_new_hybrid_keypair(key_file)
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):
        write_new_hybrid_keypair(key_file)
    assert load_hybrid_keypair(key_file).public_keys() == public
    trusted = tmp_path / "trusted.json"
    trusted.write_text(json.dumps(public), encoding="utf-8")
    assert load_trusted_public_keys(trusted) == public
    trusted.write_text(json.dumps({"ed25519": public["ed25519"]}),
                       encoding="utf-8")
    with pytest.raises(ValueError):
        load_trusted_public_keys(trusted)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"ed25519_seed_b64": "AA==",
                               "mldsa65_seed_b64": "AA=="}),
                   encoding="utf-8")
    with pytest.raises(ValueError, match="32 bytes"):
        load_hybrid_keypair(bad)


def test_cli_generate_sign_verify(monkeypatch, tmp_path, capsys):
    import aurix.cli as cli

    key_file = tmp_path / "key.json"
    monkeypatch.setattr(sys, "argv", [
        "aurix", "--workspace", str(tmp_path),
        "--generate-hybrid-keypair", str(key_file), "--json"])
    cli.main()
    public = json.loads(capsys.readouterr().out)["public_keys"]
    trusted = tmp_path / "trusted.json"
    trusted.write_text(json.dumps(public), encoding="utf-8")

    class FakeOrchestrator:
        def __init__(self, *a, **k):
            pass

        def run(self, task, context):
            return RESULT

    monkeypatch.setattr(cli, "create_provider", lambda: object())
    monkeypatch.setattr(cli, "Orchestrator", FakeOrchestrator)
    monkeypatch.setattr(sys, "argv", [
        "aurix", "--workspace", str(tmp_path), "do it",
        "--report-run", "run.json",
        "--report-signing-key-file", str(key_file), "--json"])
    cli.main()
    report = json.loads(capsys.readouterr().out)["report"]
    assert report["integrity_algorithm"] == "sha256+ed25519+mldsa65"

    monkeypatch.setattr(sys, "argv", [
        "aurix", "--workspace", str(tmp_path),
        "--verify-run-report", "run.json", "--require-hybrid-report",
        "--report-trusted-public-keys", str(trusted), "--json"])
    cli.main()
    assert json.loads(capsys.readouterr().out)["valid"]

    monkeypatch.setattr(sys, "argv", [
        "aurix", "--workspace", str(tmp_path),
        "--verify-run-report", "run.json", "--json"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 1
    assert json.loads(capsys.readouterr().out)["status"] == "unpinned"

    monkeypatch.setattr(sys, "argv", [
        "aurix", "--workspace", str(tmp_path),
        "--report-signing-key-file", str(key_file), "task"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
