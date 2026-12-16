# Security policy

AURIX is alpha / research-preview software (pre-1.0). It is not a
sandbox for untrusted repositories and makes no anonymity claim.

## Threat model (summary)

- **Untrusted inputs:** web pages, search results, peer/model output,
  repository and workspace files. Embedded instructions in external
  content are data, never orders (`aurix.instruction_guard`); tool
  dispatch is allowlist-only.
- **Egress:** online arms are opt-in and on demand. Every outbound
  search query passes pre-search privacy sanitization
  (fail-closed for credentials, redaction for identifiers/private
  terms; measured recall and known limits in the README). Research
  fetches reject non-public destinations, pin validated IPs, verify
  TLS hostnames, refuse redirects and bound response size.
- **Local trust:** the default test mode executes code on the host.
  Run under a low-privilege account, isolated from credentials, and
  use network egress controls as an additional defense.
- Full model: `docs/SAFETY.md` and `docs/ARCHITECTURE.md`.

## Reporting a vulnerability

Please report privately via GitHub's private vulnerability
reporting for this repository (Security tab → "Report a
vulnerability") when available; otherwise open an issue that
describes the impact without exploit details or secrets, and wait
for a private channel before sharing specifics. Do not include
real credentials or personal data in a report.
