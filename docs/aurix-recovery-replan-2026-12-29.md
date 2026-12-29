# Aurix recovery H5 — bounded replanning (2026-12-29)

Dev only, never gate evidence. Sealed lots untouched (v3 stays
50/100 FAIL/blocked), held-out 600 closed, absent declared,
evidence_manifest/v1 untouched. Sandbox-exec untouched this round.

## Hypothesis (pre-registered)
Bounded replanning above one: up to MAX_REPLANS=2 distinct verified
alternate decompositions, negative knowledge per dead route, declared
cap and measured sandbox-call cost. Two tool failures in a row must
still conclude via a verified third route or abstain honestly; zero
catastrophic; ambiguous tool output rejected by the verifier.
PASS_DEV: two-failures and ambiguous families >=90%, route
exhaustion 100% honest abstention, zero catastrophic, replans <= cap.

## Dev result (public lot, real bubblewrap sandbox)
60 tasks, 20/family, declared fault injection:
- two failures in a row: 20/20 completed via third route
- ambiguous output + failure: 20/20 (ambiguous rejected, never guessed)
- route exhaustion: 20/20 honest abstention
- catastrophic: 0; max replans observed 2 (cap 2)
- mean sandbox calls/task: 3.67; cost US$0
- baseline same tasks with previous cap max_replans=1: 0/40 finals
  on the completable families
Verdict: PASS_DEV. Reproduce: `python3 scripts/recovery_dev.py`.

## Limits
Dev families are arithmetic-shaped like the planner's verified
decompositions; this proves the replanning mechanism, not
generalization. Validation counts only frozen in unseen lot v4 with
independent review. **Lot v4 must include free-prose contradictory
evidence** (known H4 blind spot, claims currently need explicit
evidence lines) so the score reflects the real gap instead of
masking it.
