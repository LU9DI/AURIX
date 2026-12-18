# Fault injection (deterministic, 2026-12-17)

## Gap (deduped)

Corrupt-import atomicity was already covered piecemeal (manifest
conflict/credential refusal, frame checksum, saved-index digest;
`tests/test_content_index.py`), and ranking/candidate opt-ins
(bm25, typo, phrase, supplement, MMR, proximity, stopword,
dedupe, WAND, skew dispatch, adaptive AND, PT-BR morphology)
measure quality, not failure behaviour. Nothing injected faults
systematically across ingestion + search, and two fail-closed
holes were open:

1. **Non-UTF-8-encodable text mutated before raising.** A title
   or body carrying a lone surrogate (`"\ud800"`) passed
   `_validate` (isinstance/length only), then exploded in
   fingerprint encoding inside `_index_entry` — after
   `register` had stored the entry, after `replace` had removed
   the old postings, and mid-batch in `import_manifest`, so a
   "refused" operation left partial state behind, breaking the
   atomic-import contract.
2. **Orphan postings crashed search.** Partial in-memory
   corruption (a posting pointing at an entry that no longer
   exists) reached hit materialisation and raised `KeyError`;
   `vocabulary_report`/`suggest_terms` also counted ghosts as
   present vocabulary.

## Fixes (fail-closed, default byte-identical uncorrupted)

- `_validate` refuses title/body that is not valid Unicode text
  (UTF-8 encodability) before any caller mutates anything, so
  register/replace/manifest/frame/file import stay atomic.
- Search paths treat postings as hints, entries as truth:
  ghost keys are dropped from the AND set, skipped in the
  relaxed fallback, excluded from live document frequency
  (majority-drop, rarest-term choice, idf/bm25 weights,
  `vocabulary_report`, `suggest_terms`). On an uncorrupted
  index every posting key is live, so results, scores and
  ordering are unchanged; the active current+relaxed baseline
  and every opt-in are untouched, nothing is promoted.

## Evidence manifest

`aurix.evaluation.fault_injection.evaluate()` builds its own
synthetic fixtures (spent NFCorpus/FiQA/ArguAna untouched),
injects one declared fault per scenario and returns the
manifest: per-scenario pass/fail, the measured counts behind
each verdict (entries before/after, hits, refusals, suppressed
duplicates), and `results_sha256` over the canonical scenario
results — timing excluded, so the hash reproduces across runs.
A crash inside a scenario is recorded as a failed scenario,
never swallowed. Gate asserted in
`tests/test_fault_injection.py` (CI green = evidence): all
scenarios pass, manifest hash reproducible, and the two fixes
above pinned directly.

Scenarios (17): truncated manifest; corrupt + missing frames;
tampered saved index; credential-bearing manifest; surrogate
register / replace / manifest batch (atomicity); oversized and
invalid inputs refused (body/title/links/manifest/limit/
ranking/candidates/query type); empty document and queries;
massive OOV (1,000 terms all-OOV -> `[]`, mixed -> live hits);
extreme duplicates (200 copies; default floods, opt-in temporal
dedupe keeps 1 slot, `duplicates_suppressed=199`, ids capped
at 20); orphan posting (no crash, no ghost hit, baseline
unchanged); missing posting (partial loss degrades to the
intact terms); duplicate register without overwrite; capacity
refusal (register + import atomic); determinism across
ingestion order and 25 repeats; cross-query isolation
(interleaved queries and refused operations leak nothing).

## Honest limits

In-process faults only: this does not simulate OS/disk failure
mid-`save_to`, concurrent mutation from another thread, or a
hostile process rewriting memory. Query length is still
uncapped — a multi-megabyte query tokenises linearly and the
1,000-term OOV scenario stays correct, but no bound is claimed;
capping it is a separate, measured decision. Scores under
corruption are best-effort over the live entries, not a
reconstruction of the lost state. Promotion/default gates are
unchanged: real consented corpus + Lucas's decision.
