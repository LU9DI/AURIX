# AURIX architecture

```text
CLI -> bounded orchestrator -> provider protocol -> local/compatible inference
                          -> policy-gated tools -> optional REA static-analysis adapter
                          -> memory protocol (SQLite / optional Neon)
                          -> structured trace events (planned)
```

## REA-assisted open-source research

The research workflow and its limits are documented in [`reverse-engineering/`](reverse-engineering/README.md). Each investigation must pin an upstream revision, record source-level evidence and license status, separate facts from inference, and use isolated experiments for runtime claims. The REA adapter is a bounded analysis interface, not a sandbox.

## Efficiency hypothesis

Token count is only one metric. Evaluate task success, regression rate, model calls, tokens where available, wall-clock latency, peak memory, tool failures, and human interventions. Candidate optimizations include context pruning, repository maps, content hashing, exact-result caching, compact task state, and smaller-model routing. Multi-agent calls should be included only when ablations show net value.

## Memory

Store compact reusable facts and task outcomes, not indiscriminate transcripts. Records should have provenance, timestamp, scope, and deletion behavior. Do not persist secrets. SQLite is the local default; PostgreSQL/Neon is optional. Add vector search only after retrieval benchmarks justify its complexity and cost.

## Planned task loop

1. Parse task and workspace scope.
2. Gather repository facts deterministically.
3. Draft a small, verifiable plan.
4. Invoke model reasoning when useful.
5. Execute one approved action at a time.
6. Run relevant tests and inspect the diff.
7. Report evidence, uncertainty, and remaining work.

## Context assembly and observability

The CLI assembles a bounded context from selected text files, prioritizing project entry points and excluding common environment/SSH secret filenames. Context files are untrusted data and are never executed by context assembly. This is a heuristic, not a complete secret scanner: do not point AURIX at a workspace containing secrets unless you have reviewed the behavior and configured exclusions.

Generation metadata is appended as JSON Lines under `.aurix/runs.jsonl` by default. It includes provider class, elapsed time, character counts, and approximate token estimates—not prompts, completions, or API keys. Character-based estimates are useful for rough local comparisons only and do not reflect actual tokenizer or provider billing data.

## Evaluation contract

`aurix.evaluation.benchmark` accepts a JSON array of tasks and simple `must_contain` acceptance terms. The report is deterministic in schema but model outputs and latency are not. Use a fixed model/version, repeated runs, task-specific checks, and human review for meaningful comparisons. Keyword pass rates alone are not a claim of general intelligence.

## Read-only tool loop

The orchestrator accepts a bounded JSON protocol (`final`, `need_context`, or `tool_call`). Model-callable inspection tools include `list_files`, `read_file`, `search_text`, `git_status`, and `git_diff`; `read_file` supports bounded line ranges with line numbers. Tool names are dispatched by an explicit allowlist, not reflection. Tool results are added to the next prompt as untrusted data. `AURIX_MAX_STEPS` bounds the number of model calls. The loop does not write project files or expose arbitrary shell execution. Git inspection uses fixed read-only commands, with repository-root checks and bounded output. This is a safety boundary, not a sandbox: model inputs and retrieved repository data still require careful handling.

Workspace tools enforce root-relative paths, reject symlink paths, skip common generated directories and sensitive file names, and cap result sizes. These controls reduce accidental exposure but are not a substitute for running the agent under a low-privilege OS account and isolating it from credentials.

## Historical baseline (recovered 2026-12-11, preserved)

Baseline definition consolidated by the owner on 2026-12-11 and
recovered as the reference to preserve: **AURIX is a local-first
agent — planner / executor / verifier — with verifiable
autonomy.** Recovering this baseline does not authorize
architectural changes that contradict earlier decisions; later
work is evolution measured against it, not a replacement of it.

Mapping to the current tree (honest stage, not a claim of
completion): planning (`aurix/planning.py`, bounded orchestrator
loop), execution under policy gates (`aurix/agent_tools.py`,
`aurix/autonomy.py`, allowlisted tools, no arbitrary shell), and
verification (`aurix/evaluation/`, `aurix/instruction_guard.py`,
audit/evidence records) — each step bounded, inspectable and
replayable. The offline brain / online arms below are the
local-first evolution of the same baseline (brain = planner/
verifier on-device, arms = executor surfaces on demand), and
ranking experiments such as IDF stay opt-in, never default,
until a held-out gate promotes them.

## Offline brain / online arms (objective and current stage)

Objective (unchanged): AURIX as its own internet, integrated with
AEGIS as one surface/host. Current stage is a measured slice toward
it, not a reduced goal. Separation of concerns:

- **Brain (offline, on-device):** local providers, local semantic
  cache (`aurix.offline_brain.SemanticCache`, lexical TF-IDF/cosine,
  TTL expiry, explicit invalidation by doc/source, measured reuse
  stats) and local index answer without network. Learned content
  carries provenance; credential-like content is never learned.
- **Arms (online, on demand only):** search/fetch/MCP arms activate
  only on a local miss under the operator's configuration. Nothing
  leaves unsanitized: `PrivacySanitizer` runs before any egress —
  credentials block the whole query (fail-closed, secret never
  echoed), identifiers/private terms are redacted. The SearXNG
  research adapter (`aurix.research`) enforces the same gate itself,
  so no caller can bypass it.
- **Return path:** arm output is untrusted data. It passes a clean
  extractor and the instruction guard (embedded page instructions
  are flagged/stripped, never obeyed; the user's instruction is the
  only authority), then is learned into the local cache/index so
  the next answer is offline.

AEGIS integration surface (2026-12-15): `aurix.host_contract`
is the versioned, JSON-safe host contract (ops: describe, search,
open, follow_link, pin_tab, close_space, close_tab, prefetch,
back, forward, state, snapshot, restore; search hits carry
`open_id` to pass verbatim to open/pin_tab, since the local `id`
collides across sources; coded fail-closed errors, no state
change on malformed/unknown requests, external URLs refused,
independent navigation state per host; navigation ops return
state with each space title/body re-sanitized at read time like
search/ask/open_cache -- private terms/PII redacted, embedded
instructions dropped with `flagged_count`, credential-bearing
content suppressed as `[redigido]` while space/id/current_index
stay for addressing). AEGIS is one host
speaking it; no host is privileged and no code is shared between
projects. Wiring it into a real
AEGIS client/network remains future work; until then no anonymity
or parity claim is made.

Brain over the same contract (2026-12-15): attaching an
`OfflineBrain` (`HostContract.from_index(..., brain=...)`, whose
index must be the surface index) adds ask/feedback/cache_stats/
invalidate_cache ops; without a brain they return the coded
`brain_unavailable` error and change nothing. The host cannot
enable arms/network through the contract (`online` is operator
configuration on the brain; an `online` field in a request is
rejected), and any arm egress still passes the brain's
pre-search sanitization. `ask` sources are addressable: learned
docs carry `cache_id` (for feedback/invalidate_cache, exactly
one of doc_id/source), index hits carry `open_id` (for open) --
never both. Verified end-to-end in
`tests/test_host_contract_brain.py`: sanitized egress (email
redacted before the arm sees the query), credential query
blocked with zero arm calls, second ask served from cache with
zero new egress, useful feedback teaching a held-out paraphrase
offline, explicit invalidation forcing re-learn.

Cache learning (2026-12-15): explicit user feedback teaches the
semantic cache -- useful feedback adds bounded query-vocabulary
aliases to the doc (persisted in snapshots, old snapshots still
import), not-useful feedback demotes (score x0.5 each, cap 3,
removal stays explicit via invalidation). Measured on an
author-written fixture: held-out paraphrase hits 0/6 -> 6/6
(paraphrases share 3/4 tokens with the feedback query); that is
vocabulary bridging, not a generalisation/parity claim.

Ranking experiment (2026-12-15, reversible, maintainer decision
pending): `ContentIndex.search(ranking="idf")` is opt-in only;
the default ordering is unchanged. On a labelled author-written
fixture biased toward rare terms (relevant doc has the rare term
in its title, distractor repeats common terms): current top1
0/10 MRR 0.500, idf top1 10/10 MRR 1.000. Same result set either
way. This justifies keeping the experiment, not flipping the
default without a real-corpus measurement. Held-out check
(2026-12-15, `aurix/evaluation/ranking.py`): deterministic
labelled synthetic corpus (360 docs, 12 topics, graded qrels from
the generating topic/subtopic, 48 specific+broad queries) --
current top1 48/48 MRR 1.000 nDCG@10 0.8938; idf top1 48/48
MRR 1.000 nDCG@10 0.8922 (0 wins/2 losses/46 ties; other seeds
-0.0043..+0.0015). Synthetic, not a real-corpus claim, but it
falsifies "idf always wins": outside the biased fixture idf is
neutral-to-slightly-worse, so it stays opt-in and the default
stays `current` pending a real corpus and maintainer decision. Decision
record, blockage evidence and pre-registered promotion
criteria: `docs/RANKING_IDF_DECISION.md`. The fail-closed
real-corpus loader for that future measurement now exists
(`aurix/evaluation/corpus_loader.py`: declared provenance with
allowlisted licence + canonical SHA-256 over entries/queries,
held-out/independent-qrels declarations required, whole-corpus
refusal on any doubt, criteria 2-3 reported without promoting);
no real corpus has been loaded and no new ranking evidence
exists yet.

Pre-search sanitization: bare long hex (>=32 chars, incl.
colon/dash-grouped and 0x-prefixed) is now redacted unless an
explicit public context with matching length precedes it
(git/commit/sha1=40, sha256/checksum=64, md5=32, sha512=128);
generic "hash <hex>" redacts. Adversarial corpus recall 25/25
(was 21/22), legitimate public-hex queries preserved.
