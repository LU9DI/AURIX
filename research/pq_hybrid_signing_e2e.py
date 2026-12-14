"""Assinatura hibrida Ed25519+ML-DSA-65 opt-in p/ manifesto de report.

Superficie existente: aurix/reports.py integridade = sha256 do JSON
canonico (recomputavel por quem adultera: gerador adversarial forja
evidencia valida). Braco: envelope hibrido opt-in sobre o mesmo
payload canonico, biblioteca cryptography (ML-DSA FIPS 204), sem
algoritmo proprio, feature-detect fail-closed, default sha256 intacto.

Gate fixado ANTES de implementar/rodar (2026-12-14): PASSOU iff
roundtrip sign/verify 100/100 manifestos variados AND adulteracao de
manifesto rejeitada AND adulteracao de assinatura (cada alg) rejeitada
AND downgrade (remover ML-DSA, remover Ed25519, trocar algorithm p/
sha256/ed25519-only) rejeitado sob politica require_hybrid AND chave
confiavel errada nao verifica AND re-assinatura com chave do atacante
nao verifica contra chave confiavel fixada AND overhead bytes/tempo
vs classico (sha256 e Ed25519-only) medido e registrado. Vetores
oficiais NIST: NAO usados (sem download nao verificado)
declarado.
Miss=FALHOU
opt-in.
"""
from __future__ import annotations

import copy
import json
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
THRESHOLDS = {
    "gate": "roundtrip100/100 AND tamper manifesto/assinaturas rejeitado "
            "AND downgrade rejeitado require_hybrid AND chave errada "
            "nao verifica AND re-sign atacante nao verifica vs chave "
            "fixada AND overhead medido",
    "fixed_before_running": "2026-12-14",
    "official_vectors": "not used (no unverified download)"}


def main():
    from aurix.signing import (
        generate_hybrid_keypair, hybrid_available, sign_report,
        verify_signed_report)
    assert hybrid_available(), "cryptography ML-DSA ausente: fail-closed"
    kp = generate_hybrid_keypair()
    attacker = generate_hybrid_keypair()
    trusted = kp.public_keys()

    def manifest(i):
        return {"schema_version": 2, "run_id": f"run-{i}",
                "task": f"tarefa {i}", "verified": i % 3,
                "rows": [{"id": j, "score": i * j} for j in range(5)]}

    signed = [sign_report(manifest(i), kp) for i in range(100)]
    roundtrip = sum(verify_signed_report(
        r, require_hybrid=True, trusted_public_keys=trusted)["valid"]
        for r in signed)

    base = signed[0]
    def check(mutant):
        return verify_signed_report(
            mutant, require_hybrid=True,
            trusted_public_keys=trusted)["valid"]

    m = copy.deepcopy(base)
    m["verified"] = 999
    tamper_manifest = check(m)
    m = copy.deepcopy(base)
    sig = m["integrity"]["signatures"]["mldsa65"]
    m["integrity"]["signatures"]["mldsa65"] = (
        ("A" if sig[0] != "A" else "B") + sig[1:])
    tamper_mldsa_sig = check(m)
    m = copy.deepcopy(base)
    sig = m["integrity"]["signatures"]["ed25519"]
    m["integrity"]["signatures"]["ed25519"] = (
        ("A" if sig[0] != "A" else "B") + sig[1:])
    tamper_ed_sig = check(m)
    downgrades = []
    m = copy.deepcopy(base)
    del m["integrity"]["signatures"]["mldsa65"]
    downgrades.append(check(m))
    m = copy.deepcopy(base)
    del m["integrity"]["signatures"]["ed25519"]
    downgrades.append(check(m))
    m = copy.deepcopy(base)
    m["integrity"]["algorithm"] = "sha256"
    downgrades.append(check(m))
    m = copy.deepcopy(base)
    m["integrity"]["algorithm"] = "ed25519"
    downgrades.append(check(m))
    wrong_key = verify_signed_report(
        base, require_hybrid=True,
        trusted_public_keys=attacker.public_keys())["valid"]
    forged = copy.deepcopy(base)
    forged["verified"] = 999
    forged = sign_report(forged, attacker)
    attacker_resign = check(forged)

    # Overhead: bytes do envelope e tempo mediano vs classico.
    import hashlib
    from aurix.reports import _report_digest
    payload = manifest(0)
    classical = {"algorithm": "sha256", "digest": _report_digest(payload)}
    env_bytes = len(json.dumps(base["integrity"]).encode())
    classical_bytes = len(json.dumps(classical).encode())

    def timed(fn, n=50):
        ts = []
        for _ in range(n):
            t = time.perf_counter()
            fn()
            ts.append(time.perf_counter() - t)
        return round(statistics.median(ts) * 1000, 3)

    sign_ms = timed(lambda: sign_report(manifest(1), kp))
    verify_ms = timed(lambda: verify_signed_report(
        base, require_hybrid=True, trusted_public_keys=trusted))
    sha_ms = timed(lambda: hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()).hexdigest())
    checks = {
        "roundtrip_100": roundtrip == 100,
        "tamper_manifest_rejected": not tamper_manifest,
        "tamper_mldsa_sig_rejected": not tamper_mldsa_sig,
        "tamper_ed_sig_rejected": not tamper_ed_sig,
        "downgrade_rejected": not any(downgrades),
        "wrong_key_rejected": not wrong_key,
        "attacker_resign_rejected": not attacker_resign,
        "overhead_measured": env_bytes > classical_bytes and sign_ms > 0}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": "pq-hybrid-signing-report-manifest",
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": THRESHOLDS, "checks": checks,
              "verdict": verdict,
              "numbers": {"roundtrip": f"{roundtrip}/100",
                          "envelope_bytes": env_bytes,
                          "classical_sha256_bytes": classical_bytes,
                          "overhead_bytes": env_bytes - classical_bytes,
                          "sign_median_ms": sign_ms,
                          "verify_median_ms": verify_ms,
                          "sha256_median_ms": sha_ms},
              "limit": "modelo testado: atacante sem chave privada e "
                       "verificador com chave publica confiavel fixada; "
                       "sem vetores oficiais (sem download)"}
    out = pathlib.Path(__file__).parent / (
        "results-pq-hybrid-signing-2026-12-14.json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["numbers"]), checks, verdict)


if __name__ == "__main__":
    main()
