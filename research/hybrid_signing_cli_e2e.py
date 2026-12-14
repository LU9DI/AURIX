"""Integracao opt-in assinatura hibrida em reports.py + CLI.

Superficie: signing.py existia isolado; write_run_report sempre sha256,
verify_run_report tratava envelope hibrido como missing_integrity, e
attach_audit recalculava sha256 (downgrade silencioso se um report
hibrido chegasse la). Braco: write opt-in com keypair, verify com
require_hybrid/chave confiavel fixada, attach recusa hibrido sem
re-assinar, CLI gera keypair (arquivo 0600, sem overwrite, so chaves
publicas no stdout), assina com --report-signing-key-file e verifica
com --require-hybrid-report/--report-trusted-public-keys. Default
sha256 intacto.

Gate fixado ANTES de implementar/rodar (2026-12-14): PASSOU iff
20/20 reports assinados via write_run_report verificam valid com
chave fixada AND 0/20 valid sem fixar (unpinned) AND adulteracao
rejeitada AND report sha256 sob require_hybrid rejeitado
(downgrade_rejected) AND attach_audit em hibrido recusado com arquivo
byte-identico AND default sha256 segue valid AND CLI: gerar keypair
0600 sem overwrite, verify fixado exit0, verify sem fixar exit1,
verify sha256+require exit1, chave de assinatura sem --report-run
exit2. Miss=FALHOU; opt-in, sem claim alem do modelo (chave publica
fixada fora de banda).
"""
from __future__ import annotations

import json
import pathlib
import stat
import subprocess
import sys
import tempfile
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
THRESHOLDS = {
    "gate": "20/20 pinned valid AND 0/20 unpinned valid AND tamper "
            "rejected AND sha256 require_hybrid downgrade_rejected "
            "AND attach hybrid refused byte-identical AND default "
            "sha256 valid AND CLI gen0600/no-overwrite/verify0/"
            "unpinned1/downgrade1/misuse2",
    "fixed_before_running": "2026-12-14"}


def main():
    from aurix.orchestrator import TaskResult
    from aurix.reports import attach_audit_to_run_report, verify_run_report, write_run_report
    from aurix.signing import load_hybrid_keypair

    root = pathlib.Path(__file__).resolve().parents[1]

    def cli(*argv):
        return subprocess.run(
            [sys.executable, "-m", "aurix.cli", *argv], cwd=root,
            capture_output=True, text=True, timeout=60, check=False)

    with tempfile.TemporaryDirectory(prefix="aurix-signing-cli-") as tmp:
        ws = pathlib.Path(tmp)
        key_file = ws / "hybrid-key.json"
        gen = cli("--workspace", str(ws), "--generate-hybrid-keypair",
                  str(key_file), "--json")
        assert gen.returncode == 0, gen.stderr
        public = json.loads(gen.stdout)["public_keys"]
        mode = stat.S_IMODE(key_file.stat().st_mode)
        overwrite = cli("--workspace", str(ws),
                        "--generate-hybrid-keypair", str(key_file))
        trusted_file = ws / "trusted.json"
        trusted_file.write_text(json.dumps(public), encoding="utf-8")
        keypair = load_hybrid_keypair(key_file)
        assert keypair.public_keys() == public
        private = json.loads(key_file.read_text())
        assert all(v not in gen.stdout for v in private.values())

        result = TaskResult("completed", "ok", 1, [])
        pinned = unpinned_valid = 0
        for i in range(20):
            write_run_report(ws, f"signed-{i}.json", task=f"t{i}",
                             result=result, provider="Fake",
                             signing_keypair=keypair)
            pinned += verify_run_report(
                ws, f"signed-{i}.json", require_hybrid=True,
                trusted_public_keys=public)["valid"]
            unpinned_valid += verify_run_report(
                ws, f"signed-{i}.json")["valid"]
        unpinned_status = verify_run_report(ws, "signed-0.json")["status"]

        data = json.loads((ws / "signed-0.json").read_text())
        data["task"] = "forged"
        (ws / "tampered.json").write_text(json.dumps(data))
        tamper = verify_run_report(ws, "tampered.json",
                                   require_hybrid=True,
                                   trusted_public_keys=public)

        write_run_report(ws, "plain.json", task="plain", result=result,
                         provider="Fake")
        plain_default = verify_run_report(ws, "plain.json")
        plain_required = verify_run_report(
            ws, "plain.json", require_hybrid=True,
            trusted_public_keys=public)

        before = (ws / "signed-0.json").read_bytes()
        try:
            attach_audit_to_run_report(ws, "signed-0.json",
                                       audit_result={})
            attach_refused = False
        except ValueError:
            attach_refused = True
        attach_identical = (ws / "signed-0.json").read_bytes() == before

        cli_pinned = cli("--workspace", str(ws), "--verify-run-report",
                         "signed-0.json", "--require-hybrid-report",
                         "--report-trusted-public-keys",
                         str(trusted_file), "--json")
        cli_unpinned = cli("--workspace", str(ws), "--verify-run-report",
                           "signed-0.json", "--json")
        cli_downgrade = cli("--workspace", str(ws), "--verify-run-report",
                            "plain.json", "--require-hybrid-report",
                            "--report-trusted-public-keys",
                            str(trusted_file), "--json")
        cli_misuse = cli("--workspace", str(ws),
                         "--report-signing-key-file", str(key_file),
                         "some task")

    checks = {
        "pinned_20_of_20": pinned == 20,
        "unpinned_0_valid": unpinned_valid == 0
        and unpinned_status == "unpinned",
        "tamper_rejected": not tamper["valid"],
        "sha256_downgrade_rejected":
            plain_required["status"] == "downgrade_rejected"
            and not plain_required["valid"],
        "attach_refused_identical": attach_refused and attach_identical,
        "default_sha256_valid": plain_default["valid"]
        and plain_default["algorithm"] == "sha256",
        "cli_keygen_0600_no_overwrite": mode == 0o600
        and overwrite.returncode != 0,
        "cli_verify_pinned_exit0": cli_pinned.returncode == 0
        and json.loads(cli_pinned.stdout)["valid"],
        "cli_verify_unpinned_exit1": cli_unpinned.returncode == 1
        and json.loads(cli_unpinned.stdout)["status"] == "unpinned",
        "cli_verify_downgrade_exit1": cli_downgrade.returncode == 1
        and json.loads(cli_downgrade.stdout)["status"]
        == "downgrade_rejected",
        "cli_misuse_exit2": cli_misuse.returncode == 2,
    }
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {
        "experiment": "hybrid-signing-cli-integration",
        "generated_at": datetime.now(UTC).isoformat(),
        "thresholds": THRESHOLDS, "checks": checks, "verdict": verdict,
        "numbers": {"pinned_valid": f"{pinned}/20",
                    "unpinned_valid": unpinned_valid,
                    "key_file_mode": oct(mode),
                    "cli_exits": [cli_pinned.returncode,
                                  cli_unpinned.returncode,
                                  cli_downgrade.returncode,
                                  cli_misuse.returncode]},
        "limit": "chave publica fixada fora de banda; custodia da "
                 "chave privada e do operador; sem vetores oficiais"}
    out = (pathlib.Path(__file__).parent
           / "results-hybrid-signing-cli-2026-12-14.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["numbers"]), checks, verdict)


if __name__ == "__main__":
    main()
