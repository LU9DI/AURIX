# BEIR FiQA + ArguAna — one-shot cross-domain holdout (pre-registered)

Status at registration (2026-12-16): **not yet executed**. This
document is frozen in the commit that introduces it; its SHA-256
and the merge commit hash are published in the collaboration
issue before the runner executes. After publication of results
both collections are spent for this variant: no tuning, no
re-adjustment, no re-run to fill in a metric.

## Why

`candidates="relaxed"` was promoted to the active baseline
(`current+relaxed`, bm25 opt-in) on NFCorpus evidence only
(holdout 200 + reserved 123, both spent; see
`docs/BEIR_NFCORPUS_HOLDOUT.md`). NFCorpus must not be reused.
This protocol measures the frozen variant once on two untouched
cross-domain BEIR collections: FiQA-2018 (finance QA) and
ArguAna (argument retrieval).

Virginity caveats, declared up front: FiQA was never downloaded
or measured in this project before this registration. An
ArguAna archive already existed in local scratch and the
NFCorpus record mentions a prior AND aggregate on it (median
candidate count 1, the query itself); relaxed was never measured
on ArguAna, but it is not pristine for the AND baselines. No
"fully virgin" claim is made for ArguAna.

## Data and licences

Official BEIR archives, MD5 verified against the published
values before parsing; SHA-256 of the downloaded archives is
published with the results. Data is used for local measurement
only (`consent_basis=public-license`) and is never redistributed
from this repository.

| dataset | documents | test queries judged | qrels | published MD5 |
|---|---|---|---|---|
| FiQA-2018 | 57,638 | 648 | binary, ~2.6/query | `17918ed23cd04fb15047f73e6c3bd9d9` |
| ArguAna | 8,674 | 1,406 | binary, 1/query | `8ad3e3c2a5867cdced806d6503f29b99` |

Licence record: BEIR/Hugging Face dataset cards declare
CC BY-SA 4.0 for both; the BEIR paper lists FiQA-2018's original
licence as not reported by its authors, and ArguAna upstream as
CC BY 4.0 (mirror CC BY-SA 4.0). No consent is invented beyond
the public licence.

## Containment decisions (fixed before measuring)

- **Full corpus, no subsampling.** FiQA's 57,638 documents exceed
  the default `ContentIndex` bound (10,000) and the manifest
  loader caps (32 MB file; ArguAna queries are full arguments,
  median ~1,077 chars, over the 500-char manifest query cap).
  Subsampling the corpus would change the task and inflate
  nDCG, so instead: `ContentIndex(max_entries=...)` is an
  explicit per-instance opt-in (default still 10,000, hard
  ceiling 200,000, every import/load path honours the instance
  bound), and `load_beir_zip` verifies the MD5, caps member
  sizes, refuses duplicate ids and bad grades, and registers
  every document through the normal validation. The product
  default bound does not move.
- **All judged test queries**, sorted by id; behavioural
  duplicates counted and kept (denominator = full judged set).
  The SHA-256 digest of the sorted ids is published with the
  results (it is determined by the archive, not by outcomes).
- **Self-document exclusion (BEIR rule), both datasets:** a
  retrieved document whose id equals the query id is removed in
  every arm before metrics. Structural count at registration:
  ArguAna 1,298/1,406 queries are in the corpus; FiQA 55/648.
- **Absent qrel documents kept:** ArguAna ships 5 qrels pointing
  at documents absent from the corpus. They stay in the ideal
  ranking (unretrievable relevant), as BEIR evaluates; no query
  or judgment is dropped or repaired.

## Arms and metrics

Explicit arms only (`candidates` always passed, the active
default cannot contaminate a baseline), `limit=100`:

- `current+and` (historical), `bm25+and`,
  `current+relaxed` (active baseline), `bm25+relaxed`
  (measured variant).

Per arm/dataset: nDCG@10, P@10 (grade>=1 / 10), MRR with
grade>=1 (binary qrels have no grade 2; grade-2 fields are
reported as null, never as a fake zero), empty queries n/N and
share, latency median/p95. Paired deltas relaxed vs AND of the
same ranking via the existing harness (bootstrap CI95, 10,000
resamples, seed 20261216, empty-cause strata, negative
controls). Wins/losses are structurally one-sided (non-empty
AND results are returned unchanged); the delta and its CI are
the evidence.

## Publication

Results — including negative ones — are published in the
collaboration issue with: merge commit hash, archive MD5 +
SHA-256, selected-id digests, the full table, and the statement
that the one-shot was executed with no posterior tuning on
these collections. A download/MD5 failure stops the run and is
reported as-is; no source or mirror is swapped without a new
pre-registration.
