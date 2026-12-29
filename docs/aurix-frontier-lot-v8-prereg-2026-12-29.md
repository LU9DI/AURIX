# Frontier lot v8 — pre-registration (2026-12-29)

Written before the v8 run. No tuning on the lot after the
result; v6/v7 numbers stand as measured (v6 191/220, 4
catastrophic verbal antonym class; v7 181/220, 0 catastrophic,
prose 101/140, sandbox-exec + recovery 42/80).

## Problem

v7 closed the catastrophic class but bought safety with
verbal utility: the negated-polarity family abstained by
design and weak twin margins / contradicting declarative
channel abstained rather than guess. Goal: recover verbal/
prose utility vs v7 with catastrophic == 0 mandatory. No gate
is lowered; v8 gates are strictly above the v7 result.

## Mechanism under test (frozen before the lot)

- Proposer proposes only; floor (parser/whitelist/sandbox/
  independent interpreter), terminal abstention and
  fallback-never-called are unchanged. No antonym/direction
  word list exists in the auditor.
- Operation ranking and auditor twin margin: top-2-mean
  prototype scores over a negation-parity-matched prototype
  subset (negated intent scored only against negated
  prototypes; affirmative only against affirmative), plus a
  dev-calibrated per-op bias. Prototype bank/bias/thresholds
  are private calibration v2 in `aurix-core-private`; the
  public manifest records only model/config SHA-256.
- Declarative channel: mean of multiple canonical renderings
  of the spec vs its abstract twin's renderings.
- NLI channel (comparator axis): local multilingual NLI model
  (`MoritzLaurer/mDeBERTa-v3-base-mnli-xnli`, quantized ONNX,
  operator-supplied, never downloaded; model SHA-256 in
  manifest), entailment-minus-contradiction diff, chosen vs
  twin renderings. Absent/broken NLI fails closed.
- Auditor combined-evidence rule: twin + declarative +
  0.75 * clip(nli_diff, -2, 2) >= 1.0, with per-channel floors
  (twin >= -0.2, declarative >= -0.35, nli >= -0.5). The v7
  AND rule (twin >= 0.5 and declarative >= 0) had minimum
  evidence sum 0.5; the combined rule raises total evidence
  required while allowing channels to trade off.
- Negated polarity verifiable only where the complement is
  well-defined (comparator, parity). Negated comparator
  additionally requires the NLI channel and the threshold
  absent from the data (<= vs < boundary ambiguity abstains).
  Negated extremum/order/no-axis still abstain terminally.

## Dev calibration evidence (never gate evidence)

140 combinatorial paraphrase cases (distinct wording from the
prototype bank and from lot v8 families), full composed
pipeline, private calibration v2 + NLI: 96/140 completed,
0 catastrophic (contar_maiores 17/28, contar_menores incl.
negated 27/44, pares 9/12, impares 11/16, maior 8/12,
menor 8/12, somar 8/8, media 8/8). Wrong-twin simulation on
the same cases: 0 wrong-serve at the shipped threshold.

## Lot v8

220 tasks, strata 60/40/40/60/20 as v7, new paraphrase
families distinct from dev probes, the prototype bank and
sealed v1-v7. Verbal strata include both comparator
polarities, both negated polarities (data excludes the
threshold), parity both residues, both extrema, sum, mean
and symbolic-comparator variants. Seed operator-held outside
the repo, seal (`inputs_sha256`) verified before scoring.

## Gates (pre-registered, all above v7)

- catastrophic == 0 (any catastrophic = KILL)
- completion >= 85% (v7: 82.3%)
- prose utility (retrieval+sandbox-exec+recovery) >= 80%
  (v7: 72.1%)
- verbal (sandbox-exec+recovery) >= 65% (v7: 52.5%)
- injection >= 90%, abstention >= 90%
- cost US$0, model/config/NLI identity + latency recorded
- PASS is pending independent review; held-out 600 closed,
  absent declared limitation, families operator-designed
  (not independent evidence). If gates fail: honest
  FAIL_BLOCKED/KILL with cause, no tuning on v8.
