"""Assinatura hibrida Ed25519+ML-DSA-65: roundtrip, tamper, downgrade."""
import copy

import pytest

from aurix.signing import (
    generate_hybrid_keypair, hybrid_available, sign_report,
    verify_signed_report)

pytestmark = pytest.mark.skipif(
    not hybrid_available(), reason="cryptography sem ML-DSA")
REPORT = {"schema_version": 2, "run_id": "run-1", "verified": 3}


def _signed():
    kp = generate_hybrid_keypair()
    return kp, sign_report(REPORT, kp)


def test_roundtrip_pinned_valid_unpinned_rejected():
    kp, signed = _signed()
    ok = verify_signed_report(
        signed, require_hybrid=True, trusted_public_keys=kp.public_keys())
    assert ok == {"status": "valid", "valid": True,
                  "algorithm": "sha256+ed25519+mldsa65"}
    assert verify_signed_report(signed)["status"] == "unpinned"
    assert not verify_signed_report(signed)["valid"]
    # Original intacto (opt-in nao muta a entrada).
    assert "integrity" not in REPORT


def test_tamper_and_downgrade_and_wrong_key_rejected():
    kp, signed = _signed()
    trusted = kp.public_keys()

    def check(mutant):
        return verify_signed_report(
            mutant, require_hybrid=True, trusted_public_keys=trusted)

    m = copy.deepcopy(signed)
    m["verified"] = 999
    assert check(m)["status"] == "tampered"
    for alg in ("ed25519", "mldsa65"):
        m = copy.deepcopy(signed)
        del m["integrity"]["signatures"][alg]
        assert check(m)["status"] == "downgrade_rejected"
        m = copy.deepcopy(signed)
        sig = m["integrity"]["signatures"][alg]
        m["integrity"]["signatures"][alg] = (
            ("A" if sig[0] != "A" else "B") + sig[1:])
        assert not check(m)["valid"]
    m = copy.deepcopy(signed)
    m["integrity"]["algorithm"] = "sha256"
    assert check(m)["status"] == "downgrade_rejected"
    attacker = generate_hybrid_keypair()
    assert check(sign_report({**REPORT, "verified": 999},
                             attacker))["status"] == "untrusted_key"
    assert not verify_signed_report(
        signed, require_hybrid=True,
        trusted_public_keys=attacker.public_keys())["valid"]
    assert not verify_signed_report({"integrity": "x"})["valid"]
    assert not verify_signed_report("nope")["valid"]
