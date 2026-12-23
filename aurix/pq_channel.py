"""Opt-in hybrid X25519+ML-KEM-768 sealed channel for tool messages.

``aurix.signing`` already gives hybrid Ed25519+ML-DSA-65 authenticity
for report manifests. This module is the complementary half: hybrid
*confidentiality* for a tool-call/tool-result payload addressed to a
pinned recipient. The session key is HKDF-SHA256 over BOTH shared
secrets (ephemeral X25519 and ML-KEM-768, FIPS 203), so breaking only
the classical or only the post-quantum component does not recover it;
the payload itself is AES-256-GCM with the whole envelope header as
associated data. No home-grown algorithm: ``cryptography`` provides
every primitive and is NOT a hard dependency (optional extra
``aurix-agent[signing]``) -- every entry point feature-detects it and
fails closed instead of silently downgrading to classical-only.

Trust model, stated plainly: sealing proves nothing about the sender
(anyone holding the recipient public keys can seal a message). It
protects the payload in transit/at rest against everyone except the
recipient key holder. Pair it with ``aurix.signing`` when sender
authenticity is also required. Private seeds are held by the caller;
this module never writes them anywhere. Nothing here is wired into
the agent core: the default tool path is unchanged until a caller
explicitly seals/opens a message.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass
from typing import Any

ALGORITHM = "x25519+mlkem768+hkdf-sha256+aes256gcm"
ENVELOPE_KIND = "aurix-pq-sealed-tool-message-v1"
_DOMAIN = b"AURIX-PQ-TOOL-CHANNEL-V1\x00"
_MAX_PAYLOAD_BYTES = 1 << 20
_MAX_CONTEXT_CHARS = 128
# Exact component sizes: X25519 public 32, ML-KEM-768 public 1184 /
# ciphertext 1088 (FIPS 203), AES-GCM nonce 12.
_SIZES = {"x25519": 32, "mlkem768": 1184}
_ENVELOPE_FIELDS = {
    "kind", "algorithm", "context", "recipient_fingerprint",
    "ephemeral_x25519_public", "mlkem768_ciphertext", "nonce",
    "ciphertext",
}


class PqChannelError(ValueError):
    """Malformed, downgraded, tampered or mis-addressed envelope."""


class PqChannelUnavailableError(PqChannelError):
    """cryptography with ML-KEM support is absent; fail closed."""


def _primitives():
    try:
        from cryptography.hazmat.primitives.asymmetric import (
            mlkem, x25519)
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.hashes import SHA256
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        # Probe the exact classes: older cryptography lacks ML-KEM.
        mlkem.MLKEM768PrivateKey
        mlkem.MLKEM768PublicKey
    except (ImportError, AttributeError) as exc:
        raise PqChannelUnavailableError(
            "hybrid PQ channel requires cryptography with ML-KEM "
            "support (install aurix-agent[signing]); refusing to "
            "downgrade to classical-only") from exc
    return x25519, mlkem, AESGCM, SHA256, HKDF


def pq_channel_available() -> bool:
    try:
        _primitives()
    except PqChannelUnavailableError:
        return False
    return True


@dataclass(frozen=True)
class RecipientKeyPair:
    """Raw private material (X25519 32 B, ML-KEM-768 seed 64 B).

    Caller owns custody; never log or persist via this module.
    """

    x25519_private: bytes
    mlkem768_private: bytes

    def public_keys(self) -> dict[str, str]:
        x25519, mlkem, *_ = _primitives()
        x_pub = x25519.X25519PrivateKey.from_private_bytes(
            self.x25519_private).public_key().public_bytes_raw()
        ml_pub = mlkem.MLKEM768PrivateKey.from_seed_bytes(
            self.mlkem768_private).public_key().public_bytes_raw()
        return {"x25519": _b64(x_pub), "mlkem768": _b64(ml_pub)}


def generate_recipient_keypair() -> RecipientKeyPair:
    x25519, mlkem, *_ = _primitives()
    return RecipientKeyPair(
        x25519_private=x25519.X25519PrivateKey.generate(
        ).private_bytes_raw(),
        mlkem768_private=mlkem.MLKEM768PrivateKey.generate(
        ).private_bytes_raw())


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(value: Any, field: str, size: int | None = None) -> bytes:
    if not isinstance(value, str):
        raise PqChannelError(f"{field} must be base64 text")
    try:
        raw = base64.b64decode(value, validate=True)
    except Exception as exc:
        raise PqChannelError(f"{field} is not valid base64") from exc
    if size is not None and len(raw) != size:
        raise PqChannelError(f"{field} must be {size} bytes")
    return raw


def _checked_public_keys(public_keys: Any) -> dict[str, bytes]:
    if not isinstance(public_keys, dict) or set(public_keys) != set(_SIZES):
        raise PqChannelError(
            "recipient public keys must contain exactly x25519 and "
            "mlkem768 (hybrid; single-component is a downgrade)")
    return {name: _unb64(public_keys[name], name, size)
            for name, size in _SIZES.items()}


def recipient_fingerprint(public_keys: dict[str, str]) -> str:
    raw = _checked_public_keys(public_keys)
    digest = hashlib.sha256(_DOMAIN)
    for name in ("x25519", "mlkem768"):
        digest.update(name.encode("ascii") + b"\x00" + raw[name])
    return digest.hexdigest()


def _checked_context(context: Any) -> str:
    if (not isinstance(context, str) or not context
            or len(context) > _MAX_CONTEXT_CHARS):
        raise PqChannelError(
            f"context must be 1..{_MAX_CONTEXT_CHARS} characters")
    return context


def _header_bytes(header: dict[str, Any]) -> bytes:
    return _DOMAIN + json.dumps(
        header, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")


def _session_key(shared_secrets: tuple[bytes, bytes],
                 header: dict[str, Any]) -> bytes:
    _, _, _, SHA256, HKDF = _primitives()
    if any(len(secret) != 32 for secret in shared_secrets):
        raise PqChannelError("shared secret has unexpected length")
    if shared_secrets[0] == b"\x00" * 32:
        raise PqChannelError("degenerate X25519 shared secret")
    return HKDF(
        algorithm=SHA256(), length=32,
        salt=hashlib.sha256(_header_bytes(header)).digest(),
        info=_DOMAIN + b"session-key",
    ).derive(shared_secrets[0] + shared_secrets[1])


def seal_tool_message(payload: dict[str, Any],
                      recipient_public_keys: dict[str, str], *,
                      context: str) -> dict[str, Any]:
    """Seal a JSON tool payload to the pinned recipient public keys."""
    x25519, mlkem, AESGCM, *_ = _primitives()
    if not isinstance(payload, dict):
        raise PqChannelError("payload must be a JSON object")
    context = _checked_context(context)
    raw_public = _checked_public_keys(recipient_public_keys)
    plaintext = json.dumps(
        payload, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")
    if len(plaintext) > _MAX_PAYLOAD_BYTES:
        raise PqChannelError("payload exceeds the 1 MiB channel limit")
    ephemeral = x25519.X25519PrivateKey.generate()
    x_shared = ephemeral.exchange(
        x25519.X25519PublicKey.from_public_bytes(raw_public["x25519"]))
    ml_shared, ml_ciphertext = mlkem.MLKEM768PublicKey.from_public_bytes(
        raw_public["mlkem768"]).encapsulate()
    header = {
        "kind": ENVELOPE_KIND,
        "algorithm": ALGORITHM,
        "context": context,
        "recipient_fingerprint": recipient_fingerprint(
            recipient_public_keys),
        "ephemeral_x25519_public": _b64(
            ephemeral.public_key().public_bytes_raw()),
        "mlkem768_ciphertext": _b64(ml_ciphertext),
        "nonce": _b64(os.urandom(12)),
    }
    key = _session_key((x_shared, ml_shared), header)
    ciphertext = AESGCM(key).encrypt(
        _unb64(header["nonce"], "nonce", 12), plaintext,
        _header_bytes(header))
    return {**header, "ciphertext": _b64(ciphertext)}


def open_tool_message(envelope: dict[str, Any],
                      recipient: RecipientKeyPair, *,
                      expected_context: str) -> dict[str, Any]:
    """Open a sealed envelope; raises PqChannelError on any failure.

    Downgraded (missing component / swapped algorithm), tampered,
    wrong-recipient and wrong-context envelopes are all rejected;
    there is no classical-only fallback path.
    """
    x25519, mlkem, AESGCM, *_ = _primitives()
    expected_context = _checked_context(expected_context)
    if not isinstance(envelope, dict) or set(envelope) != _ENVELOPE_FIELDS:
        raise PqChannelError("envelope fields are not the hybrid set")
    header = {k: envelope[k] for k in _ENVELOPE_FIELDS - {"ciphertext"}}
    if header["kind"] != ENVELOPE_KIND or header["algorithm"] != ALGORITHM:
        raise PqChannelError("downgrade rejected: not a hybrid envelope")
    if header["context"] != expected_context:
        raise PqChannelError("context mismatch")
    if header["recipient_fingerprint"] != recipient_fingerprint(
            recipient.public_keys()):
        raise PqChannelError("envelope is addressed to another recipient")
    ephemeral_public = _unb64(
        header["ephemeral_x25519_public"], "ephemeral_x25519_public", 32)
    ml_ciphertext = _unb64(
        header["mlkem768_ciphertext"], "mlkem768_ciphertext", 1088)
    nonce = _unb64(header["nonce"], "nonce", 12)
    ciphertext = _unb64(envelope["ciphertext"], "ciphertext")
    if len(ciphertext) > _MAX_PAYLOAD_BYTES + 16:
        raise PqChannelError("ciphertext exceeds the channel limit")
    try:
        x_shared = x25519.X25519PrivateKey.from_private_bytes(
            recipient.x25519_private).exchange(
                x25519.X25519PublicKey.from_public_bytes(ephemeral_public))
        ml_shared = mlkem.MLKEM768PrivateKey.from_seed_bytes(
            recipient.mlkem768_private).decapsulate(ml_ciphertext)
    except PqChannelError:
        raise
    except Exception as exc:
        raise PqChannelError("key agreement failed") from exc
    key = _session_key((x_shared, ml_shared), header)
    try:
        plaintext = AESGCM(key).decrypt(
            nonce, ciphertext, _header_bytes(header))
    except Exception as exc:
        raise PqChannelError(
            "decryption failed: tampered or wrong key") from exc
    try:
        payload = json.loads(plaintext.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise PqChannelError("plaintext is not a JSON object") from exc
    if not isinstance(payload, dict):
        raise PqChannelError("plaintext is not a JSON object")
    return payload
