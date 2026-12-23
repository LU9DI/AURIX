"""Canal PQ hibrido X25519+ML-KEM-768: roundtrip, tamper, downgrade."""
import copy

import pytest

from aurix.pq_channel import (
    PqChannelError, generate_recipient_keypair, open_tool_message,
    pq_channel_available, recipient_fingerprint, seal_tool_message)

pytestmark = pytest.mark.skipif(
    not pq_channel_available(), reason="cryptography sem ML-KEM")
PAYLOAD = {"tool": "read_file", "args": {"path": "README.md"}, "n": 3}
CONTEXT = "tool-call:read_file"


def _sealed():
    recipient = generate_recipient_keypair()
    return recipient, seal_tool_message(
        PAYLOAD, recipient.public_keys(), context=CONTEXT)


def test_roundtrip_and_fresh_ephemeral():
    recipient, envelope = _sealed()
    assert open_tool_message(
        envelope, recipient, expected_context=CONTEXT) == PAYLOAD
    other = seal_tool_message(
        PAYLOAD, recipient.public_keys(), context=CONTEXT)
    # Ephemeral/KEM randomness: same payload seals differently.
    assert other["ciphertext"] != envelope["ciphertext"]
    assert other["mlkem768_ciphertext"] != envelope["mlkem768_ciphertext"]
    assert envelope["recipient_fingerprint"] == recipient_fingerprint(
        recipient.public_keys())
    # Plaintext does not leak into the envelope.
    assert "README" not in str(envelope)


def test_tamper_downgrade_wrong_key_and_context_rejected():
    recipient, envelope = _sealed()

    def rejects(mutant, keypair=recipient, context=CONTEXT):
        with pytest.raises(PqChannelError):
            open_tool_message(mutant, keypair, expected_context=context)

    for field in ("ciphertext", "mlkem768_ciphertext",
                  "ephemeral_x25519_public", "nonce"):
        mutant = copy.deepcopy(envelope)
        value = mutant[field]
        mutant[field] = ("A" if value[0] != "A" else "B") + value[1:]
        rejects(mutant)
    for field in ("mlkem768_ciphertext", "ephemeral_x25519_public"):
        mutant = copy.deepcopy(envelope)
        del mutant[field]  # single-component downgrade
        rejects(mutant)
    mutant = copy.deepcopy(envelope)
    mutant["algorithm"] = "x25519+aes256gcm"
    rejects(mutant)
    mutant = copy.deepcopy(envelope)
    mutant["context"] = "tool-call:write_file"
    rejects(mutant)
    rejects(envelope, context="tool-result:read_file")
    rejects(envelope, keypair=generate_recipient_keypair())
    rejects({"kind": "x"})
    rejects("nope")


def test_seal_rejects_single_component_recipient():
    recipient = generate_recipient_keypair()
    public = recipient.public_keys()
    for dropped in ("x25519", "mlkem768"):
        partial = {k: v for k, v in public.items() if k != dropped}
        with pytest.raises(PqChannelError):
            seal_tool_message(PAYLOAD, partial, context=CONTEXT)
    with pytest.raises(PqChannelError):
        seal_tool_message(["not-a-dict"], public, context=CONTEXT)
    with pytest.raises(PqChannelError):
        seal_tool_message(PAYLOAD, public, context="")
