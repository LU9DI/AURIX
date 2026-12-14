"""Re-assinatura no attach com keypair: opt-in, fail-closed."""
import hashlib
import json
import sys

import pytest

from aurix.orchestrator import TaskResult
from aurix.reports import (
    attach_audit_to_run_report, verify_run_report, write_run_report)
from aurix.signing import (
    generate_hybrid_keypair, hybrid_available, load_hybrid_keypair,
    write_new_hybrid_keypair)

pytestmark = pytest.mark.skipif(
    not hybrid_available(), reason="cryptography sem ML-DSA")
RESULT = TaskResult("completed", "ok", 1, [])


def _audit(tmp_path):
    proposal_dir = tmp_path / ".aurix" / "proposals"
    proposal_dir.mkdir(parents=True, exist_ok=True)
    proposal = proposal_dir / "a1b2c3d4e5f6.diff"
    proposal.write_text("--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n"
                        "-old\n+new\n", encoding="utf-8")
    return {"proposal_id": "a1b2c3d4e5f6",
            "proposal_sha256": hashlib.sha256(
                proposal.read_bytes()).hexdigest(),
            "audited_at": "2026-12-14T12:00:00+00:00",
            "status": "audit_needs_attention",
            "review": {"risk_level": "medium", "finding_count": 1},
            "verification": {"status": "not_run"},
            "application": {"performed": False}}


def test_hybrid_attach_resign_wrong_key_and_idempotent(tmp_path):
    kp, wrong = generate_hybrid_keypair(), generate_hybrid_keypair()
    audit = _audit(tmp_path)
    write_run_report(tmp_path, "run.json", task="t", result=RESULT,
                     provider="Fake", signing_keypair=kp)
    before = (tmp_path / "run.json").read_bytes()
    with pytest.raises(ValueError, match="downgrade"):
        attach_audit_to_run_report(tmp_path, "run.json", audit_result=audit)
    with pytest.raises(ValueError, match="untrusted_key"):
        attach_audit_to_run_report(tmp_path, "run.json", audit_result=audit,
                                   signing_keypair=wrong)
    assert (tmp_path / "run.json").read_bytes() == before

    att = attach_audit_to_run_report(tmp_path, "run.json",
                                     audit_result=audit, signing_keypair=kp)
    assert att["status"] == "updated" and att["audit_count"] == 1
    assert att["integrity_algorithm"] == "sha256+ed25519+mldsa65"
    assert verify_run_report(tmp_path, "run.json", require_hybrid=True,
                             trusted_public_keys=kp.public_keys())["valid"]
    before = (tmp_path / "run.json").read_bytes()
    again = attach_audit_to_run_report(tmp_path, "run.json",
                                       audit_result=audit, signing_keypair=kp)
    assert again["status"] == "unchanged" and again["audit_count"] == 1
    assert (tmp_path / "run.json").read_bytes() == before


def test_sha256_upgrade_and_tamper_refused(tmp_path):
    kp = generate_hybrid_keypair()
    audit = _audit(tmp_path)
    write_run_report(tmp_path, "plain.json", task="p", result=RESULT,
                     provider="Fake")
    att = attach_audit_to_run_report(tmp_path, "plain.json",
                                     audit_result=audit, signing_keypair=kp)
    assert att["integrity_algorithm"] == "sha256+ed25519+mldsa65"
    assert verify_run_report(tmp_path, "plain.json", require_hybrid=True,
                             trusted_public_keys=kp.public_keys())["valid"]

    write_run_report(tmp_path, "plain2.json", task="p2", result=RESULT,
                     provider="Fake")
    att = attach_audit_to_run_report(tmp_path, "plain2.json",
                                     audit_result=audit)
    assert att["integrity_algorithm"] == "sha256"
    assert verify_run_report(tmp_path, "plain2.json")["valid"]

    write_run_report(tmp_path, "forged.json", task="p3", result=RESULT,
                     provider="Fake", signing_keypair=kp)
    data = json.loads((tmp_path / "forged.json").read_text())
    data["task"] = "forged"
    (tmp_path / "forged.json").write_text(json.dumps(data))
    before = (tmp_path / "forged.json").read_bytes()
    with pytest.raises(ValueError, match="tampered"):
        attach_audit_to_run_report(tmp_path, "forged.json",
                                   audit_result=audit, signing_keypair=kp)
    assert (tmp_path / "forged.json").read_bytes() == before


def test_cli_attach_with_signing_key_file(monkeypatch, tmp_path, capsys):
    import aurix.cli as cli

    audit = _audit(tmp_path)
    key_file = tmp_path / "key.json"
    public = write_new_hybrid_keypair(key_file)
    kp = load_hybrid_keypair(key_file)
    write_run_report(tmp_path, "run.json", task="t", result=RESULT,
                     provider="Fake", signing_keypair=kp)
    monkeypatch.setattr(cli, "audit_proposal",
                        lambda *a, **k: dict(audit))
    monkeypatch.setattr(sys, "argv", [
        "aurix", "--workspace", str(tmp_path),
        "--audit-proposal", "a1b2c3d4e5f6",
        "--attach-audit-to-report", "run.json",
        "--report-signing-key-file", str(key_file), "--json"])
    cli.main()
    attachment = json.loads(capsys.readouterr().out)["report_attachment"]
    assert attachment["status"] == "updated"
    assert attachment["integrity_algorithm"] == "sha256+ed25519+mldsa65"
    assert verify_run_report(tmp_path, "run.json", require_hybrid=True,
                             trusted_public_keys=public)["valid"]

    monkeypatch.setattr(sys, "argv", [
        "aurix", "--workspace", str(tmp_path),
        "--report-signing-key-file", str(key_file), "task"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
