"""Opt-in hybrid Ed25519+ML-DSA-65 signing for run-report manifests.

The default report integrity (aurix.reports) is a bare sha256 digest:
anyone who tampers with a report can recompute it, so it detects
accidents, not a forging generator. This module adds an opt-in
hybrid signature envelope over the exact same canonical payload
(domain-separated): Ed25519 (classical) AND ML-DSA-65 (FIPS 204,
post-quantum) must both verify. No home-grown algorithm; the
``cryptography`` library provides both primitives and is NOT a hard
dependency (optional extra: ``aurix-agent[signing]``) -- every entry point feature-detects it and fails closed
(raises) instead of silently downgrading to classical-only.

Trust model, stated plainly: verification only proves provenance
against a *pinned* trusted public key (``trusted_public_keys``).
Without pinning, a self-signed envelope proves internal consistency
only, because an attacker can re-sign a forged manifest with their
own keypair; ``verify_signed_report`` reports that case as
``unpinned`` rather than ``valid`` when hybrid policy is required.
Private keys are raw seeds held by the caller; this module never
writes them anywhere.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
from dataclasses import dataclass
from typing import Any

ALGORITHM = "sha256+ed25519+mldsa65"
_DOMAIN = b"AURIX-REPORT-MANIFEST-V1\x00"


def _primitives():
    """(ed25519, mldsa) modules, or raise fail-closed if unavailable."""
    try:
        from cryptography.hazmat.primitives.asymmetric import (
            ed25519, mldsa)
        # Probe the exact class: older cryptography lacks ML-DSA.
        mldsa.MLDSA65PrivateKey
    except (ImportError, AttributeError) as exc:
        raise RuntimeError(
            "hybrid signing requires cryptography with ML-DSA support "
            "(install aurix-agent[signing]); refusing to downgrade "
            "to classical-only") from exc
    return ed25519, mldsa


def hybrid_available() -> bool:
    try:
        _primitives()
    except RuntimeError:
        return False
    return True


@dataclass(frozen=True)
class HybridKeyPair:
    """Raw private seeds (32 bytes each); caller owns custody."""

    ed25519_seed: bytes
    mldsa65_seed: bytes

    def public_keys(self) -> dict[str, str]:
        ed25519, mldsa = _primitives()
        ed_pub = ed25519.Ed25519PrivateKey.from_private_bytes(
            self.ed25519_seed).public_key().public_bytes_raw()
        ml_pub = mldsa.MLDSA65PrivateKey.from_seed_bytes(
            self.mldsa65_seed).public_key().public_bytes_raw()
        return {"ed25519": base64.b64encode(ed_pub).decode("ascii"),
                "mldsa65": base64.b64encode(ml_pub).decode("ascii")}


def generate_hybrid_keypair() -> HybridKeyPair:
    ed25519, mldsa = _primitives()
    return HybridKeyPair(
        ed25519_seed=ed25519.Ed25519PrivateKey.generate(
        ).private_bytes_raw(),
        mldsa65_seed=mldsa.MLDSA65PrivateKey.generate(
        ).private_bytes_raw())


def _canonical_payload(report: dict[str, Any]) -> bytes:
    payload = {k: v for k, v in report.items() if k != "integrity"}
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return canonical.encode("utf-8")


def sign_report(report: dict[str, Any],
                keypair: HybridKeyPair) -> dict[str, Any]:
    """Return a copy of ``report`` with a hybrid integrity envelope.

    The envelope keeps the sha256 digest (same scope as the default)
    and adds both signatures over the domain-separated canonical
    payload plus the public keys, so a verifier can pin them.
    """
    ed25519, mldsa = _primitives()
    signed = copy.deepcopy(report)
    payload = _canonical_payload(signed)
    message = _DOMAIN + payload
    ed_sig = ed25519.Ed25519PrivateKey.from_private_bytes(
        keypair.ed25519_seed).sign(message)
    ml_sig = mldsa.MLDSA65PrivateKey.from_seed_bytes(
        keypair.mldsa65_seed).sign(message)
    signed["integrity"] = {
        "algorithm": ALGORITHM,
        "scope": "canonical-json-excluding-integrity",
        "digest": hashlib.sha256(payload).hexdigest(),
        "signatures": {
            "ed25519": base64.b64encode(ed_sig).decode("ascii"),
            "mldsa65": base64.b64encode(ml_sig).decode("ascii"),
        },
        "public_keys": keypair.public_keys(),
    }
    return signed


def verify_signed_report(
        report: dict[str, Any], *, require_hybrid: bool = True,
        trusted_public_keys: dict[str, str] | None = None
) -> dict[str, Any]:
    """Verify a hybrid envelope; never raises on malformed input.

    With ``require_hybrid`` (default), anything that is not a
    complete Ed25519+ML-DSA-65 envelope -- missing signature,
    swapped ``algorithm``, sha256-only -- is rejected as a
    downgrade, and a pinned ``trusted_public_keys`` is required for
    a ``valid`` verdict. Both signatures and the digest must match.
    """
    def reject(status: str) -> dict[str, Any]:
        return {"status": status, "valid": False,
                "algorithm": ALGORITHM if require_hybrid else None}

    if not isinstance(report, dict):
        return reject("malformed")
    integrity = report.get("integrity")
    if not isinstance(integrity, dict):
        return reject("missing_integrity")
    if integrity.get("algorithm") != ALGORITHM:
        return reject("downgrade_rejected" if require_hybrid
                      else "not_hybrid")
    signatures = integrity.get("signatures")
    public_keys = integrity.get("public_keys")
    if not isinstance(signatures, dict) or not isinstance(public_keys, dict):
        return reject("downgrade_rejected")
    if set(signatures) != {"ed25519", "mldsa65"} or set(
            public_keys) != {"ed25519", "mldsa65"}:
        return reject("downgrade_rejected")
    if trusted_public_keys is not None and public_keys != dict(
            trusted_public_keys):
        return reject("untrusted_key")
    if require_hybrid and trusted_public_keys is None:
        return reject("unpinned")
    payload = _canonical_payload(report)
    if integrity.get("digest") != hashlib.sha256(payload).hexdigest():
        return reject("tampered")
    ed25519, mldsa = _primitives()
    message = _DOMAIN + payload
    try:
        ed_pub = ed25519.Ed25519PublicKey.from_public_bytes(
            base64.b64decode(public_keys["ed25519"], validate=True))
        ml_pub = mldsa.MLDSA65PublicKey.from_public_bytes(
            base64.b64decode(public_keys["mldsa65"], validate=True))
        ed_pub.verify(
            base64.b64decode(signatures["ed25519"], validate=True),
            message)
        ml_pub.verify(
            base64.b64decode(signatures["mldsa65"], validate=True),
            message)
    except Exception:
        return reject("tampered")
    return {"status": "valid", "valid": True, "algorithm": ALGORITHM}


def _b64_seed(value: Any, field: str) -> bytes:
    if not isinstance(value, str):
        raise ValueError(f"hybrid key file field {field} must be base64 text")
    try:
        raw = base64.b64decode(value, validate=True)
    except Exception as exc:
        raise ValueError(
            f"hybrid key file field {field} is not valid base64") from exc
    if len(raw) != 32:
        raise ValueError(f"hybrid key file field {field} must be 32 bytes")
    return raw


def _read_key_json(path: str | Any) -> dict[str, Any]:
    from pathlib import Path

    target = Path(path).expanduser()
    if target.is_symlink() or not target.is_file():
        raise ValueError("hybrid key file must be a regular file")
    if target.stat().st_size > 16384:
        raise ValueError("hybrid key file exceeds the 16 KB size limit")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("hybrid key file is not valid UTF-8 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("hybrid key file must contain a JSON object")
    return data


def load_hybrid_keypair(path: str | Any) -> HybridKeyPair:
    """Load caller-custodied raw seeds; errors never echo seed values."""
    data = _read_key_json(path)
    if set(data) != {"ed25519_seed_b64", "mldsa65_seed_b64"}:
        raise ValueError(
            "hybrid key file must contain exactly ed25519_seed_b64 "
            "and mldsa65_seed_b64")
    _primitives()  # fail closed before handing back an unusable keypair
    return HybridKeyPair(
        ed25519_seed=_b64_seed(data["ed25519_seed_b64"],
                               "ed25519_seed_b64"),
        mldsa65_seed=_b64_seed(data["mldsa65_seed_b64"],
                               "mldsa65_seed_b64"))


def load_trusted_public_keys(path: str | Any) -> dict[str, str]:
    """Load pinned public keys, validating exact fields and lengths."""
    data = _read_key_json(path)
    if set(data) != {"ed25519", "mldsa65"}:
        raise ValueError(
            "trusted public keys must contain exactly ed25519 and mldsa65")
    for field, size in (("ed25519", 32), ("mldsa65", 1952)):
        value = data[field]
        if not isinstance(value, str):
            raise ValueError(f"trusted public key {field} must be base64")
        try:
            raw = base64.b64decode(value, validate=True)
        except Exception as exc:
            raise ValueError(
                f"trusted public key {field} is not valid base64") from exc
        if len(raw) != size:
            raise ValueError(
                f"trusted public key {field} must be {size} bytes")
    return {"ed25519": data["ed25519"], "mldsa65": data["mldsa65"]}


def write_new_hybrid_keypair(path: str | Any) -> dict[str, str]:
    """Generate a keypair into a new 0600 file; never overwrite.

    Returns only the public keys (safe to print/pin out of band); the
    private seeds exist solely in the created file.
    """
    import os
    from pathlib import Path

    keypair = generate_hybrid_keypair()
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({
        "ed25519_seed_b64": base64.b64encode(
            keypair.ed25519_seed).decode("ascii"),
        "mldsa65_seed_b64": base64.b64encode(
            keypair.mldsa65_seed).decode("ascii"),
    }, indent=2) + "\n"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
    except BaseException:
        try:
            os.unlink(target)
        except OSError:
            pass
        raise
    return keypair.public_keys()
