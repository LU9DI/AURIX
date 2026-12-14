"""Re-assinatura no attach_audit com keypair (opt-in).

Hoje attach em report hibrido e recusado (recalcular sha256 seria
downgrade silencioso) e nao ha caminho para anexar auditoria a um
report assinado. Braco: ``attach_audit_to_run_report(...,
signing_keypair=kp)`` verifica ANTES de anexar -- hibrido exige
valid com chave publica do proprio kp fixada (keypair errado ou
report adulterado: recusa byte-identica, nunca re-assina por cima);
sha256 exige digest valid e entao faz upgrade para hibrido ao
re-assinar. Sem keypair: comportamento atual exato (hibrido
recusado byte-identico, sha256 anexa e segue sha256 valid).
Idempotente: re-attach do mesmo audit com keypair = unchanged
byte-identico. CLI: --report-signing-key-file passa a valer tambem
com --attach-audit-to-report (que ja exige --audit-proposal);
sozinho com task segue exit2.

Gate fixado ANTES de implementar/rodar (2026-12-14): PASSOU iff
20/20 attach hibrido com keypair correto updated+verify fixado
valid+audit_count1+history1(previous=digest antigo) AND 20/20
re-attach idempotente unchanged byte-identico AND 20/20 keypair
errado recusado byte-identico AND sem keypair hibrido recusado
byte-identico AND hibrido adulterado+keypair correto recusado
byte-identico AND sha256+keypair upgrade hibrido verify fixado
valid AND sha256 sem keypair segue sha256 valid AND sha256
adulterado+keypair recusado byte-identico AND CLI key-file sem
report-run/attach exit2. Miss=FALHOU; opt-in, sem claim alem do
modelo (chave publica fixada fora de banda).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
THRESHOLDS = {
    "gate": "20/20 hybrid attach correct-keypair updated+pinned-valid"
            "+audit1+history1 AND 20/20 idempotent unchanged identical"
            " AND 20/20 wrong-keypair refused identical AND no-keypair"
            " hybrid refused identical AND tampered hybrid refused"
            " identical AND sha256+keypair upgrade pinned-valid AND"
            " sha256 no-keypair stays sha256 valid AND tampered sha256"
            "+keypair refused identical AND CLI misuse exit2",
    "fixed_before_running": "2026-12-14"}


def _audit(ws):
    proposal_dir = ws / ".aurix" / "proposals"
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


def main():
    from aurix.orchestrator import TaskResult
    from aurix.reports import (attach_audit_to_run_report,
                               verify_run_report, write_run_report)
    from aurix.signing import generate_hybrid_keypair

    root = pathlib.Path(__file__).resolve().parents[1]
    result = TaskResult("completed", "ok", 1, [])
    kp, wrong = generate_hybrid_keypair(), generate_hybrid_keypair()
    public = kp.public_keys()

    def refused(ws, name, audit, **kw):
        before = (ws / name).read_bytes()
        try:
            attach_audit_to_run_report(ws, name, audit_result=audit, **kw)
            return False
        except ValueError:
            return (ws / name).read_bytes() == before

    with tempfile.TemporaryDirectory(prefix="aurix-attach-resign-") as tmp:
        ws = pathlib.Path(tmp)
        audit = _audit(ws)
        updated = idempotent = wrong_refused = 0
        for i in range(20):
            name = f"signed-{i}.json"
            write_run_report(ws, name, task=f"t{i}", result=result,
                             provider="Fake", signing_keypair=kp)
            old_digest = json.loads(
                (ws / name).read_text())["integrity"]["digest"]
            # Wrong keypair first: must refuse without touching bytes,
            # so the correct attach below still sees the original.
            wrong_refused += refused(ws, name, audit, signing_keypair=wrong)
            att = attach_audit_to_run_report(
                ws, name, audit_result=audit, signing_keypair=kp)
            data = json.loads((ws / name).read_text())
            ok = (att["status"] == "updated" and att["audit_count"] == 1
                  and att["integrity_algorithm"]
                  == "sha256+ed25519+mldsa65"
                  and verify_run_report(
                      ws, name, require_hybrid=True,
                      trusted_public_keys=public)["valid"]
                  and len(data["integrity_history"]) == 1
                  and data["integrity_history"][0]["digest"] == old_digest)
            updated += ok
            before = (ws / name).read_bytes()
            again = attach_audit_to_run_report(
                ws, name, audit_result=audit, signing_keypair=kp)
            idempotent += (again["status"] == "unchanged"
                           and again["audit_count"] == 1
                           and (ws / name).read_bytes() == before)

        write_run_report(ws, "hybrid.json", task="h", result=result,
                         provider="Fake", signing_keypair=kp)
        no_key_refused = refused(ws, "hybrid.json", audit)
        data = json.loads((ws / "hybrid.json").read_text())
        data["task"] = "forged"
        (ws / "tampered-hybrid.json").write_text(json.dumps(data))
        tampered_hybrid_refused = refused(
            ws, "tampered-hybrid.json", audit, signing_keypair=kp)

        write_run_report(ws, "plain.json", task="p", result=result,
                         provider="Fake")
        att = attach_audit_to_run_report(
            ws, "plain.json", audit_result=audit, signing_keypair=kp)
        upgrade_ok = (
            att["status"] == "updated"
            and att["integrity_algorithm"] == "sha256+ed25519+mldsa65"
            and verify_run_report(ws, "plain.json", require_hybrid=True,
                                  trusted_public_keys=public)["valid"])
        write_run_report(ws, "plain2.json", task="p2", result=result,
                         provider="Fake")
        att2 = attach_audit_to_run_report(
            ws, "plain2.json", audit_result=audit)
        plain_ok = (att2["status"] == "updated"
                    and verify_run_report(ws, "plain2.json")["valid"]
                    and verify_run_report(ws, "plain2.json")["algorithm"]
                    == "sha256")
        write_run_report(ws, "plain3.json", task="p3", result=result,
                         provider="Fake")
        data = json.loads((ws / "plain3.json").read_text())
        data["task"] = "forged"
        (ws / "plain3.json").write_text(json.dumps(data))
        tampered_plain_refused = refused(
            ws, "plain3.json", audit, signing_keypair=kp)

        key_file = ws / "key.json"
        gen = subprocess.run(
            [sys.executable, "-m", "aurix.cli", "--workspace", str(ws),
             "--generate-hybrid-keypair", str(key_file), "--json"],
            cwd=root, capture_output=True, text=True, timeout=60,
            check=False)
        assert gen.returncode == 0, gen.stderr
        misuse = subprocess.run(
            [sys.executable, "-m", "aurix.cli", "--workspace", str(ws),
             "--report-signing-key-file", str(key_file), "some task"],
            cwd=root, capture_output=True, text=True, timeout=60,
            check=False)

    checks = {
        "hybrid_attach_20_of_20": updated == 20,
        "idempotent_20_of_20": idempotent == 20,
        "wrong_keypair_20_of_20_refused": wrong_refused == 20,
        "no_keypair_hybrid_refused": no_key_refused,
        "tampered_hybrid_refused": tampered_hybrid_refused,
        "sha256_upgrade_pinned_valid": upgrade_ok,
        "sha256_default_stays_valid": plain_ok,
        "tampered_sha256_refused": tampered_plain_refused,
        "cli_misuse_exit2": misuse.returncode == 2,
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {
        "experiment": "attach-audit-resign-keypair",
        "generated_at": datetime.now(UTC).isoformat(),
        "thresholds": THRESHOLDS, "checks": checks, "verdict": verdict,
        "numbers": {"hybrid_attach_updated": f"{updated}/20",
                    "idempotent_unchanged": f"{idempotent}/20",
                    "wrong_keypair_refused": f"{wrong_refused}/20",
                    "cli_misuse_exit": misuse.returncode},
        "limit": "chave publica fixada fora de banda; custodia da "
                 "chave privada e do operador; sem vetores oficiais"}
    out = (pathlib.Path(__file__).parent
           / "results-attach-resign-2026-12-14.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["numbers"]), checks, verdict)


if __name__ == "__main__":
    main()
