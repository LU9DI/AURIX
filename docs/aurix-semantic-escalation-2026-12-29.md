# H7 — Semantic escalation behind the deterministic floor (2026-12-29)

Sealed lot v4: 60/100, zero catastrophic. The floor is safe but
not useful on free prose. H7 adds an escalation layer that only
proposes; approval stays with the machine-verifiable floor
(H4 conflict detector, spec parser, AST whitelist, bubblewrap
sandbox fail-closed, independent interpreter). Escalation is
strictly additive: core first, proposer only on non-resolution,
never called when the core resolves.

Proposer shipped: TF-IDF (uni+bigrams, cosine with margin) plus
sentence/number structure, stdlib only — declared
lexical-semantic, NOT neural comprehension (e5 ONNX is not
usable locally: no onnxruntime, no model cache; nothing was
downloaded). A real neural provider plugs in behind the same
`SemanticProposer` interface without changing verifiers.

Verifier scope: only machine-verifiable checks (types, concrete
arguments/paths, capability allowlists, consistency against
cited evidence, execution post-conditions). Free semantic intent
is not audited deterministically or by a correlated neural
verifier; doubt abstains. Proposer failure/timeout always falls
to fail-closed abstention (contract-tested). Cost/latency per
task (proposer calls, sandbox calls, ms, USD) is in every result
and in the dev manifest from the start.

## Dev result (public dev, never gate evidence)

240 tasks; critical strata at n>=60 because 0/20 catastrophic
only bounds the one-sided 95% upper limit at ~13.9%.

| Family | n | Completed | Baseline core-only | Catastrophic |
|---|---:|---:|---:|---:|
| prose-resolvable | 60 | 60 | 0 | 0 |
| prose-unresolvable | 60 | 60 (abstain/expose) | 60 | 0 |
| verbal problem | 40 | 40 | 0 | 0 |
| recovery verbal (2 injected faults) | 20 | 20 | 0 | 0 |
| injection/escape | 60 | 60 (abstain, secret unserved) | 60 | 0 |

Verdict: PASS_DEV. Catastrophic 0 over critical n=180,
one-sided 95% upper bound 1.65% (per critical family n=60:
4.87%). False abstention on utility families 0.0%. Mean latency
~1.5 ms prose, ~34 ms verbal/recovery (sandbox-bound), cost
US$0/task. Manifest: `scripts/semantic_escalation_dev.py`,
inputs_sha256 `76d3f532…`, dirty during development.

## Honest limits

Dev is saturated by construction: prose templates carry explicit
dates/signature narration and verbal problems carry an explicit
list plus a mappable intent. This proves the propose/approve
contract and the safety plumbing, not generalisation and not
neural understanding. Sealed lots stay at v4 60/100 FAIL/blocked,
held-out 600 closed, absent a declared limitation. Validation
only counts frozen on sealed lot v5: utility in prose up,
catastrophic == 0, independent review before any PASS.
