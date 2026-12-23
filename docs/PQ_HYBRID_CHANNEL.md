# PQ hybrid channel (opt-in)

Status: implemented as a library slice, **not wired into the agent
core**; the default tool path is unchanged.

Already present before this slice: hybrid Ed25519+ML-DSA-65 signing
of report manifests (`aurix/signing.py`, extra `aurix-agent[signing]`).

This slice adds the complementary confidentiality half in
`aurix/pq_channel.py`:

- Hybrid key establishment: ephemeral X25519 **and** ML-KEM-768
  (FIPS 203); the session key is HKDF-SHA256 over both shared
  secrets, so breaking only one component does not recover it.
- AES-256-GCM payload encryption with the full envelope header
  (kind, algorithm, context, recipient fingerprint, ephemeral key,
  ML-KEM ciphertext, nonce) as associated data.
- Fail-closed: without `cryptography` ML-KEM support every entry
  point raises; there is no classical-only fallback. Downgraded
  (missing component / swapped algorithm), tampered, wrong-context
  and wrong-recipient envelopes are rejected.
- Recipient public keys are pinned by the caller and bound by a
  SHA-256 fingerprint inside the authenticated header.

Honest limits: sealing proves nothing about the sender (anyone with
the recipient public keys can seal). Pair with `aurix.signing` for
sender authenticity. No claim is made about the agent core, search
quality, or any benchmark; this is transport/at-rest confidentiality
for tool payloads only, at zero added runtime cost when unused.

Tests: `tests/test_pq_channel.py` (roundtrip, tamper, downgrade,
wrong key/context). They skip when ML-KEM support is absent, matching
the existing signing tests. CI currently installs only `.[dev]`, so
these tests skip there until CI also installs `.[signing]` (workflow
edit blocked for this integration: 403 on `.github/workflows/`).
