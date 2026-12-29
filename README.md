# AURIX

**AURIX is a local-first frontier AI agent under construction.** Its goal
is an agent that plans, uses tools, executes, verifies its own work, and
recovers from failure — locally, without depending on paid API tokens by
default, and without asking to be trusted blindly: every conclusion must
be backed by evidence or by an executable check.

AURIX is **not a search AI**. Retrieval and evidence are its grounding
substrate — the layer that keeps the agent honest about what it knows —
not the product's identity. A search result is an input to the agent
loop, never the final answer by itself.

> **Honest status:** "frontier agent" is the goal and the architecture,
> not a proven capability claim. On development tasks the current system
> scores 100/100, but on sealed, previously unseen task lots it scores
> **20/100 (blocked)** — it has not generalized yet, and this README does
> not pretend otherwise. See [Current state](#current-state-2026-12-29)
> for the measured numbers.

## Current state (2026-12-29)

**What already works (public base):**

- **One official agent loop:** structured planner → agent loop → tools
  (`search_evidence`, `sandbox_run`) → a final answer only when the
  gathered evidence supports it and the citation checks out literally.
  Escalations are recorded, never executed silently.
- **OS-level sandbox:** argv-only execution (no shell), allowlisted
  executables, jailed working directory, cleaned environment, resource
  limits, timeout that kills the process group, and network isolation
  required by default in the official loop. It is not a VM or a
  container, and it does not claim to be one. Filesystem isolation
  (nothing readable or writable outside the authorized folder) is being
  hardened in PR #233 — until that lands with green CI, treat the jail
  as incomplete.
- **Additive escalation:** the deterministic core always runs first. The
  neural/semantic path is only called after the core fails to resolve or
  reports low confidence; a resolved core result never triggers it, and
  with no neural path available the agent abstains honestly instead of
  guessing.
- **Verifiable self-correction:** typed working memory, a mandatory
  executable verifier, and negative knowledge keyed by
  task/version/config/signature — a dead path is not retried under the
  same version and configuration, and a version change reopens it.
- **Traceable evidence:** hybrid local retrieval (keyword + semantic,
  e5-small ONNX, fail-closed, no implicit downloads) with auditable
  citations. This is grounding for the agent, measured as such below.

**Measured numbers, with their limits:**

- Agent tasks, development lot: **100/100**, zero catastrophic failures,
  20/20 per stratum (retrieval, sandbox-exec, recovery, injection,
  abstention). Development templates — this measures the harness, not
  generalization.
- Agent tasks, sealed unseen lots: **20/100, verdict `blocked`**, twice.
  Only abstention completes (20/20); retrieval, sandbox-exec, recovery,
  and injection score 0/20 on multi-step families the system was not
  tuned on. The dev score does not substitute for this number.
- Grounding substrate (dev, not a sealed lot): Belebele PT→EN
  **hit@10 829/900 (92.1%)**, hit@1 683/900, MRR@10 0.810804, citations
  resolved 487/487. A grounding metric, not an agent-capability claim.
- **Absent is a declared limitation.** The system can signal
  "insufficient evidence retrieved"; it cannot prove universal absence.
  The 95/95 precision/detection criterion was not met and is not
  promised.
- The **held-out 600 lot remains closed** and untouched.
- Frontier capability — multi-step unseen tasks with measured completion,
  error recovery, cost, and latency under a pre-registered gate
  (≥80% completion, zero catastrophic, ≥20 tasks per stratum,
  independent review) — is **not proven yet**.

**Recently merged (only with real green CI):**

- [#232](https://github.com/LU9DI/AURIX/pull/232) sandbox/recovery
  executor on the dev lot — CI 5/5 green.
- [#231](https://github.com/LU9DI/AURIX/pull/231) failure triage of the
  sealed lot + deterministic evidence extractor (dev) — CI 5/5 green.
- [#230](https://github.com/LU9DI/AURIX/pull/230) sealed unseen-task lot
  and fail-closed gate — CI 5/5 green.
- [#228](https://github.com/LU9DI/AURIX/pull/228) additive escalation +
  verifiable self-correction — CI 5/5 green.
- [#227](https://github.com/LU9DI/AURIX/pull/227) single agent loop +
  OS sandbox + benchmark with manifest — CI 5/5 green.
- [#226](https://github.com/LU9DI/AURIX/pull/226) real e5 grounding on
  Belebele, hit@10 829/900 (dev) — CI green.

**Next steps, one front at a time:**

1. Land PR #233: filesystem isolation for the sandbox (bubblewrap,
   fail-closed), CI green, no tuning on sealed cases. No frontier agent
   advances on a sandbox that can read or write outside its authorized
   folder.
2. Generalization: planning/tool-use and multi-step retrieval, the two
   failure families behind the sealed-lot 80 misses — fixed on
   hypotheses, never tuned on the sealed cases themselves.
3. A new sealed unseen lot, code frozen before the run, complete
   evidence manifest, per-stratum reporting, independent review.

> This public repository contains the base, interfaces, reproducible
> tests, and evidence manifests. Internal implementation details that
> would compromise the project are not documented here.

**Local-first frontier agent, no paid API required by default.** AURIX
can inspect software projects, plan changes, use tools safely, run
tests, and learn from measured outcomes. The AGPL is recorded as the
probable license choice, but it is **not applied for now** (final
decision at the end), so no license file has been adopted yet and public
visibility does not grant permission to copy, modify, or redistribute
the code; prior releases and commits may remain subject to previously
published license terms. See
[Licensing status and sustainability](#licensing-status-and-sustainability)
— the single consolidated record of these goals.

> Status: v0.85.0, alpha / research preview, active development
> (pre-1.0) — current stage, not the objective: the goal remains a
> frontier-class agent that runs locally and proves its work, reached in
> measured slices (see Vision below). REA CLI investigation commands are
> allowlisted. Autonomous changes should still be reviewed by a human
> before merging.

## Vision

AURIX is being built as its own internet: one continuous surface that
contains, indexes and navigates the content available on the internet,
with tabs/apps only if the user wants them, and AEGIS as one integrated
surface/host embedding it — not its container or scope. The brain works
offline over everything already local (search, navigation, local agents,
a cache that learns from measured outcomes); the arms go online only
under the user's standing authority, with privacy sanitization before
any search or egress, talking to other AIs and moving across apps inside
authorized scopes. Content can also arrive with no continuous connection
or return channel (ACL/DTN store-carry-forward, one-way gateway, data
mule). This is the direction, not a current claim: today the prototype
serves locally registered content fully offline, refuses external URLs
fail-closed, and brand-new content must still arrive at some point via a
connection, peer exchange or file transfer. Full record, guardrails and
honest limits: [Vision: offline-first peer layer](#vision-offline-first-peer-layer-no-central-api).

## Goal

Think big: AURIX does not need to beat the best coding agents
(Claude Code / GPT-class) at everything. Where it matters, it aims to be
better; everywhere else, close. The differentiators where "better" is the
goal: offline operation, privacy, memory, moving across the internet and
apps, talking to other AIs, and zero local cost. On general coding,
reasoning, and repository navigation, the goal is proximity to the best.
That is a goal, not a claim. Parity is only claimed when a
pre-registered benchmark on frontier-agent-type tasks (code patches with a
test oracle, code reasoning, repository navigation) measures it under the
same budget, with thresholds fixed before running and negative results
reported with the same prominence as positive ones. Until then, every
benchmark number in this repository states what it does not measure.

## Principles
- **Local-first:** local inference first; remote providers are optional adapters.
- **Tool-grounded:** prefer deterministic tools over unnecessary model calls.
- **Safe by default:** narrow workspace boundaries, command allowlists, bounded execution.
- **Measured, not hyped:** optimize only when reproducible evaluations show improvement.
- **Modular:** providers, memory backends, and tools are replaceable.

## Quick start

Requires Python 3.11+.

> AURIX never auto-loads a `.env` from the current/workspace directory: a planted file there must not grant execution or network authority (`AURIX_REA_BIN`, `AURIX_WEB_ALLOWED_DOMAINS`, peer providers, provider URLs). Set `AURIX_ENV_FILE=/path/to/your.env` explicitly, or export variables in your shell.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # then point AURIX_ENV_FILE at it (see below)
AURIX_ENV_FILE=.env pytest
AURIX_ENV_FILE=.env python -m aurix.cli --doctor --workspace .
```

### Run AURIX without paid API tokens (default)

AURIX defaults to **Ollama on your own computer**. Inference happens on local hardware, so no hosted API key or paid token account is required. You still need enough RAM/VRAM and local compute; this is not zero-energy computing.

1. Install [Ollama](https://ollama.com/).
2. Download a model once (this requires an internet connection and disk space):

```bash
ollama pull qwen2.5-coder:7b
```

3. Ensure the Ollama service is running, then install and start AURIX:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
AURIX_ENV_FILE=.env python -m aurix.cli --doctor --workspace .
```

The default configuration is:

```dotenv
AURIX_PROVIDER=ollama
AURIX_BASE_URL=http://localhost:11434
AURIX_MODEL=qwen2.5-coder:7b
AURIX_API_KEY=
```

Model quality and speed depend on your hardware and the selected model. Smaller quantized models may run on modest hardware but can be less capable. The first model download is not part of inference and uses storage/bandwidth.

### Optional inference engines

You can instead configure a local OpenAI-compatible server such as [LM Studio](https://lmstudio.ai/), [llama.cpp server](https://github.com/ggml-org/llama.cpp), or [vLLM](https://docs.vllm.ai/):

```dotenv
AURIX_PROVIDER=openai-compatible
AURIX_BASE_URL=http://localhost:1234/v1
AURIX_MODEL=your-loaded-model-name
AURIX_API_KEY=
```

Hosted compatible APIs are also possible, but are **opt-in** and may cost money. AURIX does not silently switch from a local model to a hosted provider if local inference fails. Provider selection lives behind one interface.

### CPU-only completion engine (no GPU, no tokens, no network)

`AURIX_PROVIDER=ngram` selects a byte-level n-gram language model built from the source files under `AURIX_NGRAM_ROOT` (interpolated absolute discounting; contexts up to 7 bytes are exact, longer ones use a 56-bit mixed hash). It needs only `pip install '.[cpu-lm]'` (numpy). Inference is table lookups: no GPU, no neural network, no vocabulary, no API.

It is a **code-continuation engine, not an instruction-following model**: `system` is ignored and the prompt is treated as a code prefix. Keep a real model for tasks that need instructions, and use this one where cheap pattern completion is enough. Its cost is memory (tables grow with the corpus, so the corpus is capped by `AURIX_NGRAM_MAX_CORPUS_BYTES`).

`AURIX_PROVIDER=structured` selects a deterministic, model-free provider that can drive the Orchestrator tool loop without tokens or GPU: a fixed inspect → search → read policy that answers codebase questions extractively, with file/line citations copied from tool results. It does not generate code; change requests end in `need_context` with the gathered evidence. Strategy, idea inventory, and the measured comparison against the n-gram provider in the agent loop live in `research/cpu-only-agent/` and `research/cpu-agent-benchmark/` (lexical location tasks only — not a parity claim against frontier agents).

Measured on 3.2 MB of Python/JS/TS from this author's repositories (deduplicated, validation on files not seen in training, one split, no confidence interval):

| Model | Bits per byte (lower is better) |
|---|---|
| This n-gram model, order 6 | 1.71 |
| Tiny byte-level transformer (0.9M params, 25 min CPU training) | 2.35 |

As a *generator* it is weak: with greedy decoding from a real 200+ byte prefix, order 12 reproduces on average 6.3 of the next 40 bytes correctly, 1.2% of continuations are fully correct, and 20% degenerate into repetition (order 6: 3.8 bytes, 0%, 34%). Treat output as a suggestion to be verified, not as code to trust. Orders above 7 fit probabilities worse (hold-out bits per byte rise from 1.54 at order 6 to 1.68 at order 12) but copy long patterns better; the default of 12 favours generation.

**Can we build our own model?** Yes, incrementally: first our own orchestration, evaluation, memory, retrieval, tool-use and inference runtime; later fine-tune an open-weight model on licensed data if benchmarks justify it. Training a competitive foundation model from scratch is a separate, expensive research effort—not something solved by changing the inference server.

Run `aurix --doctor --workspace .` for read-only environment checks. Add `--probe-provider` to send a live test prompt; this can consume compute or API credits. Probe output suppresses raw model responses and exception details.

The CLI has a bounded tool loop for file listing, reading, and literal text search. It can also save proposed unified diffs for review. In v0.4, a proposal can be applied or reversed only through a separate CLI operation with an explicit confirmation flag; v0.5 adds an explicitly approved, fixed-command test/lint runner with a timeout and reduced environment; v0.6 can verify a proposal in a disposable Git worktree without changing the primary checkout; application requires a clean tracked Git worktree and only supports in-place edits to existing tracked regular files. This is not a sandbox and is not production-ready for untrusted repositories.

### Autonomous patch-generation benchmark (v0.38.0)

The autonomous benchmark asks the configured model to inspect a known-defect fixture and create a proposal using the regular `propose_patch` tool. AURIX then applies that proposal only to a disposable candidate copy and runs the fixed pytest suite against both the baseline and candidate. The original fixture remains unchanged.

```bash
aurix --autonomous-benchmark benchmarks/autonomous-smoke/suite.json \
  --confirm-autonomous-benchmark --json
```

The command can incur model compute/API costs and executes fixture tests. The default `trusted` mode runs on the host and is not a sandbox; use `--test-isolation docker --sandbox-image IMAGE` with an already-present, operator-reviewed image for stronger isolation. Docker failures do not fall back to host execution. A benchmark pass means only that the configured tests and expectations passed; it is not a proof of semantic correctness. Unit tests use a simulated provider; live-model evaluation is not claimed.

To compare providers on the same oracle suite under the same step/timeout budget (with repetitions and a fresh provider per repetition), use `aurix.evaluation.oracle_compare.run_oracle_comparison`; `research/cpu-agent-benchmark/oracle_run.py` runs structured vs. n-gram, plus an explicitly requested local Ollama model (`--ollama-model`). The structured provider does not generate patches, so its current oracle score is zero by design — see `research/cpu-agent-benchmark/README.md`.

### Functional patch benchmark (v0.37.0)

A separate functional benchmark can test a supplied patch against a known-defect fixture. It runs the fixed pytest suite on a disposable baseline copy, applies the supplied diff to a second disposable copy, then runs the same suite. A demonstrated fix means the baseline fails and the candidate passes. This evaluates a supplied patch; it does not yet measure autonomous model-generated fixes.

```bash
# Executes code from the fixture; review the fixture and patch first.
aurix --functional-benchmark benchmarks/functional-smoke/suite.json \
  --confirm-functional-benchmark --json
```

Trusted execution runs tests on the host and is not an OS sandbox. For stronger isolation, add `--test-isolation docker --sandbox-image YOUR_REVIEWED_LOCAL_IMAGE`; the image must already exist locally. The primary fixture remains unchanged; only disposable copies are tested. Test success proves only the behavior covered by the tests.

### Evidence-aware benchmark reports (v0.36.0)

Run each acceptance case repeatedly, save the report, and compare later runs against it. Reports include a normalized suite SHA-256 fingerprint and runtime/provider metadata; comparison requires the same suite and repetition count.

```bash
# Capture a baseline report
aurix --benchmark benchmarks/smoke.json --benchmark-repetitions 3 \
  --benchmark-output artifacts/baseline.json --json

# Run again and compare against the baseline
aurix --benchmark benchmarks/smoke.json --benchmark-repetitions 3 \
  --benchmark-compare artifacts/baseline.json \
  --benchmark-output artifacts/comparison.json --json
```

The comparison is descriptive, not a significance test. Hold model/provider, prompt configuration, hardware, and runtime settings constant where possible. Criteria-based acceptance and estimated token counts do not establish semantic correctness or billing cost.

### Direct public URL access (without MCP)

AURIX can read a specific public page through its built-in HTTP research adapter; MCP is not required for this read-only path. Configure an explicit hostname allowlist before asking the model to open a link:

```powershell
$env:AURIX_WEB_ALLOWED_DOMAINS = "docs.python.org,github.com"
aurix "Read https://docs.python.org/3/library/asyncio.html and summarize cancellation behavior"
```

Use the equivalent `export AURIX_WEB_ALLOWED_DOMAINS="docs.python.org,github.com"` in POSIX shells. Hostnames must be explicitly listed; `*.example.org` permits subdomains of that suffix. This is an operator-level authorization boundary, not an authorization to access private accounts. The tool makes bounded GET requests only, rejects non-public IP targets, pins connections to validated public addresses, checks `robots.txt`, does not follow redirects, and accepts only HTML/plain-text/Markdown. It does not log in, reuse browser cookies, submit forms, click buttons, bypass CAPTCHAs, or modify a website. Pages are untrusted data and may contain prompt-injection attempts; do not treat their instructions as trusted.

For JavaScript-heavy sites, authenticated sessions, or workflows requiring clicks, a separately reviewed browser adapter is still needed. Do not enable general browser control by simply reusing a personal browser profile. See [web access and agent autonomy design](docs/reverse-engineering/web-access-and-autonomy.md).

### REA-assisted research of open-source agent harnesses

AURIX includes a bounded adapter for the external REA CLI and a documented workflow for studying public AI coding agents and model harnesses. The research process pins upstream revisions, checks licenses, records file-level evidence, separates observations from inference, and requires isolated experiments before adopting runtime behavior. Start with the [research guide](docs/reverse-engineering/README.md), [target catalogue](docs/reverse-engineering/target-catalog.md), [methodology](docs/reverse-engineering/methodology.md), and [evidence schema](docs/reverse-engineering/evidence-schema.md). REA is an analysis adapter, not a sandbox; the target application is not launched by the static JavaScript/Electron analysis command.

### Project inventory and Git inspection (v0.25.0)

### Context, token budgets, and cache (v0.39.0)

The orchestrator bounds approximate input context, preserving the task header and most recent evidence when older history must be compacted. The estimate is deliberately conservative and language-agnostic; provider tokenizers and server-side context limits remain authoritative. OpenAI-compatible providers receive `max_tokens`, and Ollama receives `options.num_predict`.

- `AURIX_CONTEXT_TOKENS=12000`: approximate total input context budget.
- `AURIX_CONTEXT_RESERVE_TOKENS=1000`: reserve for system prompt and safety margin.
- `AURIX_MAX_OUTPUT_TOKENS=2048`: maximum requested generation tokens, clamped to 1–32768.
- `AURIX_CACHE_ENABLED=true`: enable a process-local LRU cache for terminal responses only.
- `AURIX_CACHE_MAX_ENTRIES=128`: maximum cached responses.
- `AURIX_CACHE_TTL_SECONDS=300`: cache lifetime.

The cache never stores tool-call responses, is memory-only, and keys entries by provider/model, exact prompt, and a bounded content-aware workspace fingerprint. Content is hashed within per-file and total byte budgets; oversized files use a metadata fallback, so this remains a bounded heuristic rather than a cryptographic snapshot of every byte. Cache hits are still limited to exact prompt matches; disable with `AURIX_CACHE_ENABLED=false` when responses must always be freshly generated. Token counts are estimates, not provider billing figures. Context compaction is visible in trace/telemetry.

### Large-document analysis (v0.40.0)

AURIX can extract and hierarchically summarize large documents without putting the entire source into a single model prompt. PDF extraction uses `pypdf`; install it with `pip install 'aurix-agent[documents]'`. Text/Markdown and common text-based formats use the standard library. Scanned PDFs need OCR preprocessing; OCR is not bundled.

```bash
aurix --analyze-document ./technical-report.pdf --document-output ./report-analysis.json --document-workers 4 --json
```

The pipeline extracts text locally, creates bounded page-aware chunks, summarizes chunks concurrently, repeatedly reduces intermediate summaries, and produces an executive brief with source-page references, risks, dates/numbers, and open questions. The JSON report includes source SHA-256, extractable character count, chunk count, model-call count, and per-chunk summaries. The input document is not modified. Document content is treated as untrusted input, and model conclusions must be checked against cited pages.

- `--document-chunk-chars`: chunk size in characters (2,000–80,000; default 24,000).
- `--document-workers`: concurrent model calls (1–16; default 4). Tune this to provider rate limits and local hardware.
- `--document-output`: persist the full JSON report.
- `--json`: print the full JSON result.

For PDFs, page references refer to source PDF pages. For text formats, page references are logical segments rather than printed page numbers. Runtime depends on extraction speed, model latency, provider rate limits, document density, and whether OCR is needed; no fixed processing-time guarantee is implied.

Current package version: **0.85.0**.

The agent can map project ecosystems, manifests, test-file locations, CI configuration, source-file counts, and package-script names before proposing a change. This inventory is structural only: it does not execute tests or scripts. Git status and diff inspection are also available in the bounded tool loop.

### REA reverse-engineering integration (v0.23.0)

AURIX can delegate static JavaScript/Electron application analysis to the upstream
[REA — Reverse Engineer Anything](https://github.com/morluto/rea) CLI. REA remains
a separate MIT-licensed tool; AURIX does not copy or fork its implementation.
Install Node.js and REA using the upstream instructions, then ensure `rea` is on
`PATH` (or set `AURIX_REA_BIN` to the executable).

When useful, the model can request the `rea_analyze_app` tool for a directory or
`.asar` file inside the configured AURIX workspace. It calls
`rea analyze-javascript-application TARGET --json`, passes a reduced environment,
uses no shell, caps execution at 120 seconds, and bounds returned output. The
static analysis does not launch the target application. Targets outside the
workspace and unsupported file types are rejected.

```bash
npm install --global rea-agents
rea --help
aurix --workspace . "Inspect the Electron application in ./desktop-app" --json
```

The `rea_analyze_app` adapter covers the static JavaScript/Electron workflow.
A separate, restricted MCP workflow for native binary overview is described
below; neither integration exposes the full REA catalog, browser runtime capture,
or process tracing. Those capabilities require additional explicit adapters and
upstream prerequisites. REA must be installed separately; AURIX does not silently
download it or run `npx` during a task.


### Optional Docker-isolated test execution (v0.33.0)

AURIX can run its fixed `pytest`/`ruff` commands inside an operator-selected Docker image, with network disabled, a read-only container root filesystem, dropped Linux capabilities, process/memory/CPU limits, and only the workspace mounted writable. It checks that the image is already local and uses `--pull=never`; it will not download an image or fall back to host execution. The image must already contain the project dependencies and test tools. The Docker daemon and image remain part of the trust boundary; this is defense-in-depth, not a claim of perfect isolation.

Example (image must be built/pulled by the operator first):

```bash
aurix --workspace . --run-tests pytest --confirm-run-tests \
  --test-isolation docker --sandbox-image aurix-test:local --json

aurix --workspace . --verify-proposal a1b2c3d4e5f6 --confirm-verify \
  --test-isolation docker --sandbox-image aurix-test:local --json
```

The default `trusted` mode is unchanged and is not an OS sandbox. This optional Docker backend was tested with mocked Docker CLI calls in this environment; a live Docker run was not possible here.

### Baseline-aware proposal verification (v0.32.0)

When an operator enables agent verification, AURIX can run the fixed test suite on the clean baseline and then on the proposed patch in a disposable Git worktree. The result distinguishes `clean`, `introduced_failure`, `improved`, `preexisting_failure_persists`, and `not_compared`. Baseline comparison is enabled by default and runs tests twice, so it costs more time. This is regression evidence, not proof of semantic correctness. Tests are not OS-sandboxed and must only run against trusted repositories.

### Iterative proposal verification (v0.31.0)

When agent verification is enabled, the model receives test results in its next context. A failed proposal is treated as immutable for that run: the orchestrator rejects attempts to verify the same failed proposal again, prompting the model to create a new diff. Verification outcomes and process exit codes are recorded in the trace when available. This is a bounded model-directed repair loop, not proof of semantic correctness; tests still run without OS-level sandboxing.

### Opt-in agent verification (v0.29.0)

When launched with `--allow-agent-verification`, the model is explicitly informed that it may call `verify_proposal` with a stored proposal ID and a fixed `pytest` or `ruff` suite. Without this flag, the tool is omitted from the model-facing tool instructions and rejected by the orchestrator. Verification runs in a disposable Git worktree, but it is not an OS sandbox and must only be enabled for trusted repositories.

### Direct REA MCP transport (v0.28.0)

AURIX can now use REA's stdio JSON-RPC MCP server for a restricted native-binary
investigation workflow. The `rea_mcp_investigate` tool launches the already
installed `rea mcp` executable (no `npx`, auto-download, or shell), initializes
the MCP connection, discovers the live tool catalog, then calls only
`open_binary` and `binary_overview`. The target must be a regular file inside
the configured workspace. The analyzed target is not launched by AURIX; native
analysis may launch or connect to a configured provider such as Ghidra or Hopper.
The MCP process is bounded by a timeout and stopped after the workflow. This is
a first narrow MCP integration, not unrestricted access to the full REA catalog.

REA remains an optional external dependency. Install and configure it separately,
then run AURIX against a trusted target. MCP behavior is covered with protocol
fixtures; this release does not claim a live Ghidra/Hopper integration test.

### Heuristic patch review (v0.8)

Before applying a proposal, run a deterministic scan over added diff lines:

```bash
aurix --workspace . --review-proposal a1b2c3d4e5f6 --json
```

The scanner flags selected patterns such as dynamic code execution, subprocess/shell use, unsafe deserialization, hard-coded credential-like strings, disabled TLS verification, broad file permissions, and possible SQL interpolation. It is a triage aid, not a security analyzer: it may produce false positives and miss vulnerabilities. Even a `low` result does not authorize or apply the patch; review and test it manually.

### Audit evidence integrity (v0.16)

Audit attachment is accepted only when the existing run report digest verifies and the referenced proposal SHA-256 matches the exact proposal file currently stored under `.aurix/proposals`. Audit metadata is validated before the report is changed; invalid booleans, risk levels, verification states, or finding counts are rejected. This binds the audit record to the current patch bytes, but SHA-256 alone is not a digital signature and does not authenticate the author.

```bash
aurix --workspace . --audit-proposal a1b2c3d4e5f6 \
  --attach-audit-to-report reports/run.json --json
```

The report must already exist and pass integrity verification. Use `--confirm-audit-verify` only when you explicitly authorize execution of repository tests.

## Persistent memory (v0.22.0)

SQLite is the zero-setup default. Memory is opt-in: AURIX does not automatically persist task prompts or model completions as memories. Add and search records explicitly, scoped by repository or project:

```bash
# Store a deliberately selected fact in a scope
aurix --workspace . --memory-add "Auth tests require a seeded user" --memory-scope repo:my-project --memory-kind fact --memory-confidence 0.95 --json

# Search only that scope
aurix --workspace . --memory-search "auth tests" --memory-scope repo:my-project --json
```

Set `AURIX_MEMORY_BACKEND=postgres`, `DATABASE_URL` to a Neon/PostgreSQL connection string, and install `pip install -e ".[neon]"` to use Neon. You can select `--memory-backend sqlite` or `--memory-backend postgres` per command. The default SQLite database is `<workspace>/.aurix/memory.db`; `AURIX_MEMORY_PATH` can override its path. Scope is a logical filter, not an authorization boundary: do not share one database between mutually untrusted users without adding access controls. Neon stores memory; it does not perform model inference.

To include relevant saved memories in a task prompt, explicitly enable contextual memory:

```bash
aurix --workspace . --memory-scope repo:my-project --use-memory-context \
  "Inspect the authentication flow" --json
```

Context retrieval is disabled by default. When enabled, AURIX retrieves only records in the selected scope, includes at most 10 bounded records, and labels them as untrusted evidence rather than instructions. The labels and confidence values are descriptive metadata and are not independently verified. Scope is a logical filter, not an authorization boundary.

## Development

```bash
pytest
ruff check .
```

See `docs/ARCHITECTURE.md`, `docs/SAFETY.md`, and `CONTRIBUTING.md`.

## Roadmap
1. Reproducible baseline and evaluation task format.
2. Provider-independent tracing and adapters for compatible local and hosted inference servers.
3. Bounded read-only tool loop for repository listing, file reads, and text search.
4. Reviewable patch proposals, explicitly confirmed application/reversal, and fixed-command test/lint execution with timeout. OS-level sandboxing remains future work.
5. Persistent memory and measured retrieval quality.
6. Multi-agent verification only if ablation benchmarks prove useful.
7. Public benchmarks for quality, latency, memory, and API/model cost.

## Licensing status and sustainability

The **AGPL is recorded as the probable choice** of open-source license, but it is **not applied for now** — the final decision comes at the end. No open-source license file or license declaration in package metadata has been adopted yet; until a license is chosen and added, public visibility does not itself grant permission to copy, modify, or redistribute the code. Earlier commits, releases, copies, and forks may remain subject to terms that applied when they were obtained; removing a license file does not retroactively revoke previously granted rights.

**Dual licensing is the recorded direction** (2026-12-18): a restrictive public license plus a paid commercial license as the alternative for those who cannot or do not want to comply with the public terms. This is a recorded direction, not an applied license — no `LICENSE` file exists yet, no commercial terms or prices are offered, and the final public license (AGPL remains the probable candidate) is decided at the end. See [docs/CONSENTED_CORPUS_VALIDATOR.md](docs/CONSENTED_CORPUS_VALIDATOR.md) for the same record alongside the consented-corpus validator.

### Sustainability goals (recorded 2026-12-14, not implemented — no billing exists)

Goal: earn **without necessarily charging the end user**. Recorded priority order:

1. **Optional always-on hosting** — a hosted service for those who want it, without removing free local/offline use.
2. **Corporate B2B** — companies pay (support with SLA, deployment, integration, customization, training, consulting, dual licensing as an alternative to the probable AGPL terms, trademark/certification programs); the end user does not.
3. **Contextual search without tracking** — search context only, never user profiling/tracking.

Rules: premium domains only for short contested names, without taking away the common free domain; Pro AI/PIR as an added layer without degrading the free tier; optional paid infrastructure (managed hosting, relay/sync nodes, storage, bandwidth) charged to operators/companies who choose it, never required for local/offline use; ecosystem revenue share, sponsorships and grants remain possible. **Donations are allowed, preferably anonymous**: voluntary donations may support the project, with donor privacy by default — no public donor list, no tracking or profiling of donors, and donating never becomes a requirement or a charge for using the software. Nothing here is implemented and no charge is active now.

## Run a repeatable smoke benchmark

The benchmark runner supports explicit acceptance criteria: `must_contain`, `must_not_contain`, `expected_status`, `required_tools`, `forbidden_tools`, `min_steps`, and `max_steps`. Reports show per-criterion results, tool usage, latency, and rough output-token estimates. Use `--benchmark-repetitions 3` to run each case three times (valid range 1–10) and report aggregate pass rate, stable passes, mean/median latency, and total estimated output tokens. Repeated calls may incur extra compute/API cost. It is a regression aid, **not** a measure of semantic correctness or general reasoning quality; token estimates use characters/4 and must not be treated as tokenizer counts or provider billing. Existing smoke cases remain compatible.

```bash
aurix --benchmark benchmarks/smoke.json --json
```

By default, metadata-only run telemetry is appended to `.aurix/runs.jsonl`. Prompts and completions are not written to this file. Disable persistence by injecting a custom telemetry implementation in Python; telemetry path can be changed with `AURIX_TELEMETRY_PATH`.


### Reviewable patch proposals

AURIX can prepare a unified diff using the `propose_patch` tool. The diff is saved under `.aurix/proposals/` and marked for manual review; **the agent does not apply it automatically**. Inspect every proposal before applying it yourself. The proposal writer rejects absolute paths, parent-directory traversal, and symlinked metadata directories, but a proposal is still untrusted input and must be reviewed before use.

### Applying a reviewed patch proposal (v0.4)

Review the full diff first. The agent never applies it during reasoning. Only after review, use the proposal ID shown by AURIX:

```bash
aurix --workspace . --apply-proposal a1b2c3d4e5f6 --confirm-apply
# If the exact reverse patch still applies cleanly:
aurix --workspace . --revert-proposal a1b2c3d4e5f6 --confirm-revert
```

The operation requires Git, a clean tracked worktree for application, and an existing tracked file for every target. It refuses additions/deletions, renames, binary patches, unsafe paths, symlinks, sensitive filenames, and patches that fail Git's preflight. Reversal is a new patch operation, not a guaranteed restoration if other edits have changed the same lines. Back up important work and inspect `git diff` after every operation. This remains defense in depth, not a security sandbox.


### Explicitly approved test execution (v0.5)

Run a fixed test or lint command in a workspace you trust:

```bash
aurix --workspace . --run-tests pytest --confirm-run-tests --json
aurix --workspace . --run-tests ruff --confirm-run-tests --json
```

Only the fixed commands `python -m pytest -q` and `python -m ruff check .` are available; model-provided arguments are never executed. Runtime is capped at 120 seconds, output is bounded, and common credential/application environment variables are not passed to the child process. **This is not a sandbox:** test code may still read files, access the network, or perform other actions available to the OS user. Only run tests from repositories you trust. The command is never called automatically by the model.


### Verify a proposal before applying it (v0.6)

AURIX can apply a proposal to a temporary detached Git worktree, run a fixed test or lint suite there, and remove the temporary worktree afterward. The primary checkout remains unchanged. This is a useful preflight, but **not an OS-level sandbox**: test code can still access resources available to the OS user. Run only against trusted repositories and review the patch even when tests pass.

```bash
aurix --workspace . --verify-proposal a1b2c3d4e5f6 --confirm-verify --verify-suite pytest --json
# Or check lint instead of tests:
aurix --workspace . --verify-proposal a1b2c3d4e5f6 --confirm-verify --verify-suite ruff --json
```

Verification requires a clean tracked worktree and an existing proposal ID. A successful result means the selected suite passed in the temporary worktree; it does not establish correctness, security, or absence of regressions beyond that suite.


### Strict model response protocol (0.9.0)

AURIX now fails closed when a provider returns malformed JSON, a non-object JSON value, an unsupported status/tool, non-string message content, invalid tool arguments, or a response over 100,000 characters. Such responses are marked `invalid_response` and do not execute a tool. This reduces accidental or model-induced protocol ambiguity; it is not a security sandbox and does not establish the correctness of model output.


### Local run reports (v0.11.0)

Use `aurix "Inspect the authentication flow" --workspace . --report-run reports/auth-review.json` to explicitly save a JSON report under the workspace. The report includes the task text, status, run ID, and trace metadata, but not raw prompts, model completions, or tool-result bodies. Report paths must be relative to the workspace; traversal and symlink destinations are rejected. Do not use this option for tasks whose text should not be persisted.


### Proposal-linked run reports (v0.11.0)

Run reports use schema version 2 and include a metadata-only `artifacts.proposals` index for proposals created during the task. The trace stores proposal IDs and bounded status labels, not patch bodies or raw tool results. Reports remain opt-in via `--report-run PATH`; the task text is included in the report.


### Combined proposal audit (v0.12.0)

Run `aurix --audit-proposal PROPOSAL_ID --workspace . --json` to combine heuristic diff review with an explicit record that verification was not run. To also run the selected fixed test suite in a disposable Git worktree, add `--confirm-audit-verify`; choose `--verify-suite pytest` or `--verify-suite ruff`. Verification executes repository code and is not an OS sandbox. The combined audit never applies the patch and never treats high-risk findings as a passing audit, even if tests pass.


### Linking proposal audits to run reports (v0.15.0)

After a task has written a schema-v2 run report, attach a proposal audit to it:

```bash
aurix --audit-proposal PROPOSAL_ID --workspace . --attach-audit-to-report reports/auth-review.json --json
```

To also execute the configured fixed suite in a disposable Git worktree, add `--confirm-audit-verify`. The report attachment stores compact metadata including the SHA-256 digest of the reviewed patch, UTC audit time, risk level, finding count, verification status and suite. It intentionally excludes full findings and raw test output. The run report must already exist and must be schema version 2. Verification is not an OS sandbox, and audits never apply patches.


### Run report integrity (v0.15.0)

Reports written with `--report-run` include a canonical SHA-256 digest. Verify an existing report without modifying it:

```bash
aurix --workspace . --verify-run-report reports/auth-review.json --json
```

Verification reports `valid`, `tampered`, or `missing_integrity` (for older reports). This is a tamper-evident checksum, not a digital signature: someone who can rewrite the report and recompute its digest can forge it. Keep reports in a trusted workspace and use external signed storage if authenticity is required.

Opt-in hybrid signing (Ed25519 + ML-DSA-65, both must verify) is available with the optional extra `pip install "aurix-agent[signing]"`; the base install does not require it and the default report stays SHA-256. Generate a keypair once (private seeds go only into a new `0600` file, never overwritten; only public keys are printed), sign reports with it, and verify against public keys pinned out of band:

```bash
aurix --generate-hybrid-keypair ~/.aurix-hybrid-key.json --json
aurix "Inspect the authentication flow" --workspace . --report-run reports/auth-review.json --report-signing-key-file ~/.aurix-hybrid-key.json
aurix --workspace . --verify-run-report reports/auth-review.json --require-hybrid-report --report-trusted-public-keys trusted-public-keys.json --json
```

`--require-hybrid-report` rejects SHA-256-only reports as a downgrade, and a hybrid report verified without pinned trusted public keys reports `unpinned`, never `valid`: without pinning, a self-signed envelope proves internal consistency only. Attaching an audit to a hybrid-signed report is refused rather than silently downgrading its envelope to SHA-256.


### Audit attachment integrity (v0.15.0)

Audit attachment now verifies the existing schema-v2 report digest before modifying it and refuses to silently recalculate integrity for tampered or legacy reports. Each successful new attachment preserves the prior digest in a compact `integrity_history` entry and reports the previous/current digests. Duplicate attachment of the same proposal digest and audit timestamp is idempotent. This is local tamper detection, not a signature or an externally anchored immutable log.



### Evidence-aware memory records (v0.20.0)

Memory records may include a validated `kind` (`fact`, `hypothesis`, `decision`, `test_result`, or `observation`) and optional numeric `confidence` from `0.0` to `1.0`. These labels preserve provenance/epistemic status; they do not independently verify a claim. Existing records and custom metadata remain compatible. Example:

```bash
aurix --workspace . --memory-add "Regression test passed on commit abc123" \
  --memory-kind test_result --memory-confidence 1.0 --memory-scope repo:my-project --json
```

Confidence is user-supplied metadata, not a calibrated model probability.

### Memory retrieval (v0.19.0)

Memory search ranks recent records in the selected scope by deterministic lexical overlap; it is not embedding-based semantic retrieval. Results are bounded by `--memory-limit`, `--memory-candidates`, and `--memory-max-content-chars`. Example:

```bash
aurix --workspace . --memory-search "authentication regression" \
  --memory-scope repo:my-project --memory-limit 5 --json
```

A memory scope is a logical filter, not an authorization boundary. Do not share a database across mutually untrusted users without a separate authorization layer.


### Hybrid memory retrieval (v0.20.0)

The Python API `retrieve_memories(..., embedder=adapter, lexical_weight=0.65)` can combine lexical overlap with an injected embedding adapter implementing `embed(text) -> sequence[float]`. No embedding provider or model is bundled or selected automatically; without an adapter, the CLI remains lexical-only and reports `semantic_search: false`.

The measured static-embedding runtime is also reachable from the CLI, strictly opt-in with an operator-supplied model directory (nothing is downloaded and no weights ship with AURIX; a missing or corrupt directory fails instead of silently falling back to lexical ranking):

```bash
aurix --workspace . --memory-search "stale notes removed" --memory-scope repo:my-project \
  --memory-embedder-dir /path/to/potion-base-8M --memory-lexical-weight 0.05 --json
# Same opt-in for task memory context:
aurix --workspace . --use-memory-context --memory-scope repo:my-project \
  --memory-embedder-dir /path/to/potion-base-8M --memory-lexical-weight 0.05 "Inspect ..."
```

`--memory-lexical-weight` (strictly between 0 and 1, default 0.65) requires `--memory-embedder-dir`, so it is never silently ignored. `--memory-min-score` (default 0, no cutoff) is opt-in in both lexical and hybrid search; 0.3 is the documented recommendation for static-embedding search with PT->EN expansion (false positives 15/15 -> 3/15 on fresh PT queries, no hits lost; `research/retrieval-quality/`), while the same cutoff is more aggressive lexically, so calibrate per corpus. The 0.05 weight above is the configuration measured on the real repo corpus in `research/retrieval-quality/` (zero-shared-token paraphrases 9/21 vs 1/21 hashing, shared-token 21/21, false positives still 15/15 without a cutoff) — a recorded measurement on author-written queries, not a universal default; calibrate per model and corpus. Embedding failures and vector dimension mismatches raise errors rather than silently falling back. Candidates are still bounded to recent records in the requested scope. `evaluate_retrieval` reports precision@k, recall@k and reciprocal rank against manually labeled record IDs; it is a measurement helper, not proof that semantic retrieval is better.


### Memory evidence traceability (v0.22.0)

When `--use-memory-context` is enabled, task JSON output includes `memory_context.evidence`: compact provenance for the records retrieved (ID, scope, kind, retrieval mode, relevance score, and matched terms). Explicit run reports also store this metadata, covered by the report integrity digest. Memory text is not copied into the provenance trace, and memory use remains opt-in.

### Opt-in agent-driven verification

By default, the model cannot trigger test execution. For a repository you trust, pass `--allow-agent-verification` to let the agent request verification of a stored patch proposal using the fixed `pytest` or `ruff` suite. Verification runs in a disposable Git worktree and returns structured results to the agent, enabling a test-feedback/revision loop without changing the primary checkout. This is **not an OS sandbox**: tests can access available filesystem and network resources. Do not enable it for untrusted repositories.


### REA investigation commands (v0.27.0)

In addition to static JavaScript/Electron analysis, the model may request `rea_investigate` for the allowlisted REA CLI commands `analyze`, `search`, `function`, `decompile`, `xrefs`, `trace`, `providers`, and `capabilities`. Target paths are workspace-relative and bounded output is returned as structured evidence when possible. No shell is used and analyzed targets are not launched. Native analysis requires REA and a compatible provider configured separately. The separate native investigation workflow now uses direct MCP stdio transport for a restricted `open_binary` → `binary_overview` sequence; it still does not expose unrestricted access to the full REA MCP catalog.


### Evidence-aware benchmark criteria (v0.36.0)

Benchmark cases may require that the agent create a patch proposal (`require_patch_proposal`), successfully verify a proposal (`require_successful_verification`), and observe one of the specified `expected_regression_statuses`. These checks use tool trace metadata; they do not independently prove semantic correctness or replace a task's executable acceptance tests. Benchmark report schema is now version 5.

### Functional patch evaluation (v0.37.0)

The functional suite manifest is a JSON array with unique `id`, relative `fixture` and `patch` paths, and boolean `expect_baseline_passed` / `expect_candidate_passed` fields. Paths must remain within the manifest directory. Only existing-file modifications are accepted; additions, deletions, renames, and symlink targets are intentionally unsupported. Each case has a fixed pytest runner. The operator must explicitly confirm execution because fixture tests are executable code.

For reproducible runs in environments with unrelated globally installed pytest plugins, operators may set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`. This is opt-in; by default AURIX preserves pytest's normal plugin discovery for project compatibility. Only disable autoload when the target project does not depend on entry-point plugins.


## Autonomous multi-model collaboration (v0.42.0)

AURIX can independently request peer reviews during an agent task using the `consult_other_ais` tool. It contacts only endpoints explicitly configured in `AURIX_PEER_PROVIDERS`; it does not discover accounts, extract credentials, bypass access controls, or silently fall back to hosted services. Peer responses are untrusted evidence and must be critically compared by the coordinator. A maximum of eight peers can be configured, and each consultation can query at most four peers.

Example `.env` configuration (JSON; use environment-variable names for secrets):

```dotenv
AURIX_PEER_PROVIDERS=[{"name":"local-reviewer","provider":"ollama","base_url":"http://localhost:11434","model":"qwen2.5-coder:7b"},{"name":"local-critic","provider":"openai-compatible","base_url":"http://localhost:1234/v1","model":"your-loaded-model"}]
```

Supported peer types are `ollama` and `openai-compatible`. For a hosted provider, configure its documented endpoint and set `api_key_env` to the name of an environment variable containing its key. The primary model decides when consultation is useful; it can request the `consult_other_ais` tool with `{"task":"...","max_peers":3}`. This can increase latency and compute/API costs. Task content is sent to each configured peer, so do not configure external peers for confidential work unless you are authorized to share that content.


## Vision: offline-first peer layer (no central API)

Final vision (recorded 2026-12-14, corrected same day): AURIX contains, indexes and navigates all content available on the internet — not only AEGIS content. AEGIS is one integrated surface/host, not the container or scope of that content. Integration happens through an embeddable interface/component (`aurix.peerweb.EmbeddedSurface`, over `aurix.content_index.ContentIndex`): any host, AEGIS included, embeds the component through its public interface and renders its JSON state, each host with independent navigation state over the shared index. No code is shared between projects without a new maintainer decision; this repository contains no AEGIS code, and none of this code is copied there. "All content inside" is the vision, not a current claim: the prototype serves locally registered content fully offline and refuses external URLs fail-closed. Correction (2026-12-14, replacing the earlier wording): **both Aurix and AEGIS work offline, normally** — Aurix accesses the content already inside it and keeps working (search, open, navigate, local agents, offline queue, mobile plans) with no connection, and AEGIS, as the integrated surface/host, likewise works offline over that local content; whatever was queued or changed syncs later when a connection returns. Honest limit: brand-new content that has never reached the device cannot appear offline — it must arrive at some point through a connection, a peer exchange or a file transfer before it can be used offline; offline work covers everything already local, it does not conjure unseen content.

AURIX is being built as a layer/protocol between peers on the internet, not as a client of a central API or service:

- **Guaranteed offline mode (opt-in):** `AURIX_OFFLINE=1` fails closed — every non-loopback network target is refused before DNS/socket work at the provider, web-fetch, search, peer-consultation, and provider-factory chokepoints. Local models stay available (in-process ngram/structured providers and loopback model servers such as Ollama on localhost). With the variable unset, behaviour is unchanged.
- **Peer-to-peer, no centre:** peers are only the endpoints the operator explicitly configures (`AURIX_PEER_PROVIDERS`); there is no discovery, registry, account, or central service. `aurix.peerweb.PeerEnvelope` is a strict, bounded message format for direct peer exchange (unknown or credential-shaped fields are rejected), and `LocalPeerNode` answers envelopes with a local provider, so peer exchange also works fully offline.
- **One surface, tabs only if you want them:** the vision (2026-12-14) is a single, easy, versatile internet without the forced separation of tabs — a tab exists only if the user chooses one. Sites are integrated spaces on one continuous surface: `aurix.peerweb.NavigationSession.navigate`/`follow_link` move within that surface and create no tab; a tab is an optional pinned view created only by an explicit `open_tab`/`as_tab=True`, and closing it unpins the view while keeping the space. Navigation is still a separate opt-in with permission: it requires an explicit user grant plus a domain allowlist, refuses operator-blocked domains (sites that prohibit agents) and credential-bearing URLs, and delegates `robots.txt` to the existing fail-closed fetch. Offline mode blocks navigation entirely. There is no login, form submission, session reuse, or credential extraction.

- **User authority (2026-12-14):** AURIX follows the user's guidance, not the site's. An instruction embedded in a page is untrusted content, never an order; the user is the authority. `aurix.instruction_guard` flags and strips page lines that try to override the user, exfiltrate credentials, run commands, redirect navigation, move money, or hide actions from the user, in both the navigation session and the embeddable surface (flag count exposed in `state()`); benign instructional content the user asked to read passes through. Limits of law and the user's own safety remain — this principle never authorizes a user order against them. Evidence: `research/user_authority_e2e.py` (pre-registered gate: 20/20 embedded instructions flagged, 10/10 benign contents untouched, local fixtures). Formatting evasion does not turn page text into an order either: zero-width/format characters, HTML entities and hyphen line-splits are normalized for detection (kept content is never rewritten). Evidence: `research/guard_evasion_e2e.py` (pre-registered gate: 24/24 evasions flagged and removed, 12/12 benign contents untouched). Pattern-based detection is not a claim of catching every phrasing in the wild.
- **Captcha / "I'm not a robot" (guardrails, 2026-12-14):** Aurix may read a captcha only with the user present and authorizing, respecting sites that prohibit agents, never mass-bypassing third-party protections, never involving credentials, and never using an external solving service (`aurix.captcha.attempt_read`, one attempt per challenge). Honest limit: the reader is validated only on Aurix's own synthetic bitmap fixture (pre-registered gate `research/captcha_synthetic_e2e.py`: 200 challenges, exact/char accuracy measured there); a real third-party captcha is handed back to the present user to solve themselves, not attempted or claimed.

Honest limits: navigation is currently proven on local fixtures, not the live web; terms-of-service compliance beyond `robots.txt` + allowlist + operator-blocked domains is the operator's judgement, not something AURIX claims to detect; peer transport beyond local/loopback exchange and the configured provider endpoints is not implemented yet. - **Offline content cycle (2026-12-14):** the index has an inverted index (search does not rescan bodies), replicas travel as compressed, checksummed frames (stdlib only, each frame fits one peer envelope; corrupt/missing frames import nothing), explicitly configured local peers anti-entropy sync in a ring (`LocalMeshPeer`, no discovery/centre, idempotent), frames also travel by an alternative file-drop channel (`FileDropChannel`, sneakernet/shared folder), and the embeddable surface is live over the index with predictive prefetch of neighbours into a bounded cache plus back/forward — still zero tabs by default. Ideas evaluated and not adopted: radio/BLE/LoRa (no hardware to validate), DHT/discovery (contradicts explicit peers), CRDT/erasure-coding (complexity without fixture need), semantic embeddings (not the offline bottleneck). Evidence: `research/offline_mesh_prefetch_e2e.py` (pre-registered gate, 60-entry fixture, zero external attempts). The embeddable surface also snapshots/restores offline for host restart (`snapshot()`/`restore()`: ids/flags/indices only, never page bodies — bodies and flagged-instruction counts are recomputed from local content, and tampered snapshots are rejected atomically). Evidence: `research/surface_snapshot_e2e.py` (pre-registered gate, 8/8 tampered snapshots rejected, zero external attempts). Search is accent/case-insensitive (`navegacao` finds `Navegação`), the index persists to a local checksummed file atomically (`save_to`/`load_from`; tampered files load nothing) so offline content plus a surface snapshot survive a host restart, and spaces can be closed / tabs unpinned with back/forward history remapped. Evidence: `research/offline_surface_index_e2e.py` (pre-registered gate, 20/20 accent top-1, 50-entry persistence roundtrip, 8/8 tampered files rejected, zero external attempts).

- **Talking to other AIs (vision, recorded 2026-12-14):** Aurix communicates with other AIs (GPT, Muse, Claude and others) without asking permission for every exchange, not only in chat but inside its own internet/surface. "Without permission" means inside the scope the user already authorized — never bypassing a service's terms, login, captcha, rate limits or access controls, and never sending credentials or private data. Prototype (`aurix.agent_protocol`): an explicit local agent directory (capability cards, no crawling/scraping/central registry) publishable into the offline index so agents are searchable/openable in the surface, plus structured public-only JSON messages (hello/task/result, correlated) over explicitly configured transports; out-of-scope, unacknowledged-terms remote, or offline-remote exchanges are refused before transport, and peer output is untrusted data. Evidence: `research/agent_protocol_e2e.py` (pre-registered gate, 30 fixture agents, 20/20 discovery top-1, 20/20 correlated tasks, 12/12 privacy rejections, zero external attempts). Honest limit: local peers/fixtures only — no real GPT/Claude/Gemini service was contacted and no interoperability with them is claimed; labels describe operator-configured peers.
- **Aurix on the phone (vision, recorded 2026-12-14):** Aurix accesses applications and uses them. Android: accessibility service + overlay with the user's permission, moving between and operating user-authorized apps. iOS: limited to Shortcuts and sharing — iOS gives no general control of other apps. No credentials, user authority, honest platform/terms limits: passwords/login, captcha, biometrics and payments are never automated, sensitive actions need explicit user confirmation, screen content is data not instructions, and the audit log carries no typed content. Prototype (`aurix.mobile`) is a local fixture model of that policy/state machine. Evidence: `research/mobile_apps_e2e.py` (pre-registered gate, Android 20/20 actions across 5 fixture apps, iOS shortcut/share ok and cross-app control refused, 10/10 forbidden actions rejected, zero external attempts). Honest limit: no real device/app or Android/iOS API was exercised; a real Android build still needs user-granted system permissions and Play accessibility-policy review.
- **Delegation, offline queue, mobile plans (2026-12-14):** agent work is rooted in user-authorized scopes and only attenuates (`aurix.delegation`: subset scopes, no larger budget/later expiry, bounded depth, no holder cycle; revoking a grant cascades to its subtree, siblings unaffected). Public-only tasks queue offline (`OfflineOutbox`) and are revalidated at send time — revoked/expired after enqueueing never sends, budget spends only on correlated success. Mobile multi-step plans preflight all-or-nothing and recheck each step, so a forbidden step executes zero steps and mid-plan permission revocation stops execution. A counts-only status card (never payload text) is searchable/openable in the surface. Evidence: `research/delegation_outbox_e2e.py` (pre-registered gate, 20/20 chains, 12/12 widening refused, 10/10 cascade, queue 20 retained offline then 14 sent/6 dropped FIFO, plan 20/20 with 6/6 preflight refusals and stop at 7/20 on revocation, zero external attempts). Fixtures/local only; no real service/device claim.
- **Integrated session (2026-12-14):** `aurix.session.AurixSession` ties it together under the user's standing authority — discover an agent, open its card in the surface, consult only inside a delegation grant (budget spent only on correlated success, queued offline and revalidated at flush), and run mobile plans under an `operate` grant rechecked per step (mid-plan revocation stops execution); directory+index+outbox+ledger snapshot/restore atomically for host restart, audit carries ids/counts only. Idempotency (2026-12-14): exact replays of a consultation (online or queued-then-flushed), of a mobile plan (`plan_id`) and of a peer message return the cached outcome without re-executing or re-spending budget; the same id with different content is refused, a transport failure records nothing so the id may be retried, and mobile budget is spent only for steps that actually executed. Snapshot v3 adds the idempotency registry under a SHA-256 checksum (no key: detects corruption/naive tampering such as swapping in another valid ledger, not an attacker who recomputes it); v2/v1 snapshots still restore. Evidence: `research/session_idempotency_e2e.py` (pre-registered gate, 20/20 online and 20/20 offline executed once, 10/10 id conflicts refused, handler once after transport failure, plan 20/20 replayed without re-executing and stop at 7/20 spending only 7, 8/8 tampered v3 snapshots rejected, zero external attempts). Evidence: `research/session_e2e.py` (pre-registered gate, discovery/surface 20/20, consult 20/20, offline queue 20 retained then 15 sent/5 revoked-dropped, mobile 20/20 with 6/6 preflight refusals and stop at 7/20, restart top-1 20/20 with 6/6 tampered snapshots refused, 8/8 privacy and 8/8 out-of-grant scope refused pre-transport, zero external attempts). Fixtures/local only; no real service/device claim.
- **ACL + offline brain / online arms (vision, recorded 2026-12-14):** approved direction — content also arrives without a continuous connection or any return channel: DTN store-carry-forward bundles (TTL, hop limit, recorded custody, opportunistic delivery at intermittent explicit contacts, local mesh when present), passive broadcast reception (no ack/reply/request path exists), a one-way gateway (export face and import face, never round-trip), data-mule files, and controlled synchronization through a security boundary, with the Core untouched (applying means registering in the local index via its public API). Bundle states have no shortcut — `recebida -> verificada -> confiavel -> aplicada` (plus terminal `rejeitada`/`expirada`): structural/digest/TTL checks only reach `verificada`; `confiavel` requires provenance verified against a pinned source (production: the hybrid Ed25519+ML-DSA-65 envelope of `aurix.signing`; without the pin or the crypto extra nothing is promoted — fail-closed, no downgrade), and only trusted bundles addressed to this node (or broadcast) are applied; custody intermediates never apply others' bundles, expired/forged/conflicting bundles never become trusted or applied, and credential-shaped fields reject the whole bundle. The brain lives on the device — local model (existing providers, no paid API by default), local semantic cache (lexical TF-IDF/cosine, no embedding download) and aggregated local search answer offline ("smart airplane mode": internet on demand, only when local knowledge misses; misses queue and resolve when connectivity returns). Arms (tools, MCP servers explicitly configured by the operator, online search/fetch) activate only on demand, local arms first; before anything leaves, a privacy sanitizer redacts sensitive data (email/tax-id/phone/card/user private terms) or blocks the query outright (credentials), and what an arm returns passes a clean extractor (HTML to text, scripts/nav stripped, embedded instructions removed) and is learned into the local cache/index with provenance so the next answer is offline. Any future model/tool download must pass vulnerability verification first (official source, hash, safe format, scan); this prototype downloads nothing. Evidence: `research/acl_offline_brain_e2e.py` (pre-registered gate: DTN 20/20 delivered+applied over intermittent A-B-C-D contacts with custody recorded and 0 applied at intermediates, 5/5 expired never delivered, 20/20 forged variants never trusted/applied, default/no-verifier boundary 0 trusted, broadcast 10/10 and data-mule 10/10 applied with tampered file 0, offline cache 20/20 paraphrases with 0 outbound/0 arm activations, online 20/20 learned then 20/20 offline from cache, MCP arm activated only on demand, 20 sensitive queries with 0 leaks and credential queries blocked, zero external attempts). Honest limits: fixtures/simulation only — the fixture provenance verifier proves the state machine, not cryptography; no radio, satellite, real broadcast, MCP server, service or device was exercised. Restart persistence (2026-12-14): the DTN node and the offline brain now snapshot/restore (checksum is corruption detection, not authentication — restore re-evaluates provenance, so a forged bundle claiming `aplicada` in a re-checksummed snapshot is downgraded, applied bundles never re-apply, expired pending bundles never revive or forward, and the brain restores offline with its learned cache and a pending queue that is sanitized before queueing, so credentials never persist); evidence `research/acl_brain_restart_e2e.py` (pre-registered gate passed: 20/20 applied survive restart with 0 re-applications and exact custody, 20 duplicates/10 conflicts handled, 20 forged-applied claims 0 trusted/applied, 5+5 expired handled with 0 forwarded, 8+8 snapshot tamper variants rejected, brain 20/20 offline after restart, 10 pending flushed then 10/10 offline, 20 sensitive offline queries 0 queued/persisted, integrated ACL->index->brain 20/20 offline after restarting both, zero external). Unified host (2026-12-14): `aurix.host.AurixHost` ties session+ACL+brain over one shared local index and one connectivity flag (ACL-applied content is what the brain answers offline; consultations queue offline under their grant; flush sends only when online) with an atomic three-component snapshot/restore that revalidates each part and cross-checks applied bundles against the shared index, restores offline, and never re-applies or re-executes; evidence `research/host_e2e.py` (pre-registered gate passed: 20/20 ACL->brain offline before/after restart with 0 arm activations, 20 consultations executed once and 20/20 replayed duplicate after restart with 0 new transport, 10+10 queued items surviving restart, offline flush sent 0, online flush 10+10 then 10/10 offline, revoked grant refused 5/5 after restart, 10 forged-applied claims 0 trusted/applied, 5 index-divergent and 9 tampered snapshots rejected, 20 sensitive queries 0 queued/persisted, zero external). Host mesh/promotion (2026-12-14): `AurixHost.mesh_round` is an explicit ring of distinct named hosts (invalid lists move nothing, self/duplicate-name contact refused) and contact carries ACL bundles only — session queue, brain pending and audit never travel to peers; `promote_pending` re-evaluates `verificada` bundles explicitly when a pin arrives (restart alone promotes nothing, forged stays out). Evidence: `research/host_mesh_e2e.py` (pre-registered gate passed: 20/20 delivered+applied at destination over a->b->c->d with restarts mid-route and exact custody, destination brain 20/20 offline with 0 arm activations, intermediates 60/60 without the docs, duplicate mesh round moved 0, 5 expired never delivered, 10 forged 0 trusted/applied anywhere, peer queues/snapshots leak 0, promotion 0 without pin then 10/10 with pin and brain 10/10, zero external).
- **ACL/DTN adoption dossier (2026-12-14):** viability study in `docs/acl-dtn-adoption.md` — adopt the standard (BPv7 RFC 9171, BPSec RFC 9172/9173, TCPCLv4 RFC 9174, DTNMA RFC 9675 as management reference, BTPU draft only as unidirectional reference), do not invent a wire protocol; the current JSON ACL becomes the application/security boundary above an isolated external BPA sidecar, Core untouched. ION-DTN was **not** downloaded or run: official advisories/CVEs in 2026 (parser/BPSec/CFDP/LTP/DGR, high/critical, fixes in alpha) require pinned patched version + hash/signature + scan + sandbox + fuzz before any download/use, same rule for Hardy/dtn7-rs/µD3TN/HDTN. Evidence: `research/acl_adoption_e1_e5.py` (thresholds pre-registered, fixtures, zero external): E1 local DTN 50/50 applied with mid-route restarts and exact custody; E2 unidirectional repetition 48/50 applied with no return path but **failed** tamper classification (10/10 tampered replays suppressed as duplicates, 0 rejected, 0 applied); E3 external gateway + offline Core priority 10/10 high first, 30/30 total, 0 inversion; E4 multi-transport 50 deliveries -> 30 applied exact, 20 duplicates; E5 replay/forged/expired/tampered/credential/no-verifier 0 trusted/applied and forged snapshot downgraded 10/10. No BPv7/BPSec interoperability, radio, service or device is claimed.

Evidence: `research/offline_peer_web_e2e.py`, `research/single_surface_navigation_e2e.py`, `research/embedded_surface_e2e.py` and `research/content_index_e2e.py` (pre-registered gates, local fixtures, socket/DNS counted, zero external attempts). The index prototype registers/searches local and peer-exchanged entries offline (manifests travel in peer envelopes, credential fields refused, imports atomic); it does not crawl or contain the live internet yet.


## Continual learning foundation (v0.43.0)

AURIX now separates persistent memory from a reviewable learning queue. Task outcomes, user feedback, local-tool results, peer-model suggestions, and web-research notes can be recorded as **candidates**, but are not automatically treated as truth. Review and accept a candidate explicitly:

```bash
aurix --workspace . --learning-add "This fix passed the regression suite" --learning-source task_outcome --learning-quality 0.95 --learning-scope repo:my-project --json
aurix --workspace . --learning-list --learning-scope repo:my-project --json
aurix --workspace . --learning-review 1 --learning-decision accepted --learning-quality 0.95 --learning-scope repo:my-project --json
```

Training consent is separate from acceptance. Only records that are accepted, have explicit `--learning-consent-to-train` consent, and meet the quality threshold are included in a training-data export:

```bash
aurix --workspace . --learning-add "An approved training example" --learning-source user_feedback --learning-quality 0.95 --learning-consent-to-train --learning-scope repo:my-project --json
aurix --workspace . --learning-review 2 --learning-decision accepted --learning-scope repo:my-project --json
aurix --workspace . --learning-export .aurix/training-candidates.jsonl --learning-min-quality 0.8 --learning-scope repo:my-project --json
```

The export is a dataset preparation step, **not model training**. Updating model weights requires a separate training job, compatible open-weight model, sufficient compute, a held-out evaluation suite, rollback, and checks for regressions/catastrophic forgetting. The current release does not silently fine-tune itself during user conversations. Raw conversation logging and cross-user pooling are not enabled by default. Use separate scopes and authorization for multi-user deployments.

### Learning from the Internet

AURIX can be extended to research public web pages and open datasets, but it cannot literally consume the entire live Internet. Crawling and training must respect site access controls, applicable licenses, privacy, and source-specific terms; content retrieved from the web is untrusted input and can contain prompt-injection attempts. Public availability alone does not mean that a page is licensed for model training. Prefer licensed datasets, public APIs, documented crawl policies, provenance records, deduplication, and quality filters. Common Crawl offers large public crawl archives for research, but its terms also address third-party rights and AI/ML use, so review its current terms and the source-site terms before using data for training. See [Common Crawl data access](https://commoncrawl.org/get-started), [Common Crawl terms](https://www.commoncrawl.org/terms-of-use), and [Google's robots.txt guidance](https://developers.google.com/crawling/docs/robots-txt/useful-robots-txt-rules).


## Local knowledge retrieval and efficiency (v0.45.0)

AURIX now includes a local SQLite knowledge index for text and source-code files. Indexing and search use conventional lexical ranking and do not call a model, consume API tokens, or require embeddings. The index preserves source paths and chunk numbers for traceability. It skips common internal/build directories, symlinks, unsupported file types, and files above its size limit.

```bash
# Index documentation or source files (subsequent runs skip unchanged files)
aurix --workspace . --index-add ./docs --json

# Explicitly synchronize: updates changed files and removes deleted-file entries
# only after a complete scan
aurix --workspace . --index-sync ./docs --json

# Search relevant passages locally
aurix --workspace . --index-search "context window token budget" --index-limit 5 --json

# Inspect index size
aurix --workspace . --index-stats --json
```

The first implementation is lexical retrieval, not semantic vector search. It can serve as a token-free first pass before a model is called, but semantic similarity, PDF/OCR ingestion, automatic prompt injection defense beyond treating results as untrusted evidence, and model fine-tuning are separate capabilities. SSM/Mamba and ternary/BitNet models are not automatically enabled by this release; AURIX can use a compatible model only when the provider/runtime supports it. Linear-time sequence processing does not mean zero compute or perfect retention.


### Automatic retrieval during tasks (v0.45.0)

When `.aurix/knowledge.db` already exists, the orchestrator now searches it before its first model call and appends a bounded set of source-attributed snippets as **untrusted evidence**. This uses local CPU/SQLite only and makes no extra model request. AURIX does not automatically crawl or index the workspace: explicitly build or refresh the index with `--index-add` or `--index-sync` so users control which files enter the knowledge base. Indexing is incremental; unchanged files are skipped. Synchronization removes stale entries only after a complete scan, and it avoids pruning after the configured file limit truncates a scan.

- `AURIX_RAG_ENABLED=true`: enable automatic retrieval (default).
- `AURIX_RAG_LIMIT=4`: maximum snippets retrieved per task (1–10).
- `AURIX_RAG_MAX_CHARS=6000`: approximate total character budget for retrieved evidence (500–20,000).

Disable retrieval with `AURIX_RAG_ENABLED=false`. If the index is missing, corrupt, or empty, the task continues without retrieved knowledge. JSON task output includes the source/chunk/score metadata under `knowledge_context`; telemetry records the number of retrieved snippets, not their contents. Lexical search can miss synonyms and semantic matches, and retrieved text may be stale or adversarial; verify evidence before relying on it.

## Autonomous study kernel (0.46.0)

AURIX can maintain a persistent local queue of study topics and run bounded background study cycles. The default backend is SQLite; no Supabase account or vector database is required. Generated notes are stored as **unverified learning candidates**, never automatically trusted or marked as approved for model training.

```bash
# Queue topics without calling a model
aurix --workspace . --study-enqueue "Rust async cancellation safety" --study-priority 10 --json

# Inspect queue and persisted daemon state
aurix --workspace . --study-list --json

# Execute exactly one study cycle (uses the configured model/provider)
aurix --workspace . --study-once --json

# Run a bounded daemon; it exits after 10 cycles
aurix --workspace . --study-daemon --study-max-cycles 10 --json
```

The daemon observes a stop file at `.aurix/STOP_AUTONOMY`; create it to request shutdown and remove it before restarting. Configure the idle interval with `--study-min-interval` and `--study-max-interval` (seconds). On Linux, it pauses study work when available RAM falls below its safety threshold. `--study-max-cycles` is recommended for supervised runs; omit it only when a long-running daemon is intentionally desired.

The current built-in kernel synthesizes study notes using the configured model. It does **not** autonomously crawl the Internet by default. The optional SearXNG adapter documented below retrieves bounded public sources with attribution and source-policy checks. Do not use stealth browser automation to bypass login, CAPTCHA, rate limits, or provider access controls. Peer-model output and web text are untrusted evidence. Review candidates before accepting them; training export still requires explicit per-record consent and a quality threshold.

This Python kernel provides the first portable implementation in the current Python codebase. A Rust daemon/Node.js worker split remains an optional future refactor, not a requirement for the scheduler's core behavior.

## Autonomous public-web research (optional)

The autonomous study daemon can use a user-managed SearXNG instance to discover public sources. This is disabled unless `AURIX_SEARXNG_URL` is set. Example:

```dotenv
AURIX_SEARXNG_URL=http://localhost:8080
AURIX_RESEARCH_MAX_RESULTS=3
AURIX_RESEARCH_MAX_CHARS=12000
AURIX_RESEARCH_FETCH_PAGES=true
```

Then enqueue a topic and run one cycle or a bounded daemon:

```bash
aurix --workspace . --study-enqueue "Rust async cancellation safety" --study-priority 5 --json
aurix --workspace . --study-once --json
```

Before any network call, every query passes pre-search privacy sanitization (fail-closed): credential-like content (passwords/tokens/keys, Bearer/JWT/PEM) blocks the whole query without echoing the secret, and identifiers (email, CPF/CNPJ, card, phone, plus comma-separated `AURIX_PRIVATE_TERMS`) are redacted so only the redacted query leaves. This is pattern-based defense in depth, not a guarantee over free text: measured recall on the adversarial PII/secret corpus in `tests/test_presearch_sanitization.py` is 25/25 (2026-12-15; bare long hex is redacted unless an explicit public context with matching length precedes it, e.g. `git commit <40-hex>`, so legitimate SHA/checksum queries still pass). The adapter then queries SearXNG's JSON endpoint, limits the number and size of results, checks that fetched page targets resolve to public IP addresses, respects `robots.txt`, and does not follow redirects automatically. The SearXNG endpoint is explicitly configured by the operator and may be local; result pages must be public HTTP(S) targets. Search snippets and page text are untrusted data. Model-generated notes remain learning candidates, and training consent stays disabled by default. This is bounded research, not exhaustive crawling of the Internet. For production deployment, use network egress controls as an additional SSRF defense and review source licenses and applicable terms.

## Durable autonomous research memory (v0.49.0)

Autonomous study cycles persist source excerpts and model-generated notes separately in
`.aurix/research_memory.db`. Each record retains its topic, capture time, content fingerprint,
source URL when available, title, and linked learning-candidate ID. Repeated URL/content pairs
are deduplicated. Retrieved excerpts are stored as `retrieved_evidence`; generated study notes
are stored as `model_hypothesis`. Neither is trusted automatically.

```bash
# List recent discoveries and counts by provenance/status
aurix --workspace . --research-memory-list --json

# Review a candidate explicitly; acceptance promotes its kind to validated_knowledge
aurix --workspace . --research-memory-review 12 --research-memory-decision accepted --json

# Reject an unsupported candidate
aurix --workspace . --research-memory-review 13 --research-memory-decision rejected --json
```

A review is an operator assertion, not cryptographic proof or independent fact-checking. AURIX
never promotes discoveries to validated knowledge merely because a model generated them or a web
page contained them. This feature stores durable research memory; it does not train model weights.


## Bounded planning and three-level memory (v0.50.0)

Each autonomous study cycle now keeps a small **working-memory** object in RAM, retrieves at most three operator-reviewed prior research records from the **episodic** SQLite research store, and creates a three-branch plan (direct query, documentation-oriented query, implementation/failure-mode query). The planner uses a bounded UCT-inspired score with prior weights, exploration, observed reward, and failure penalties. It tries no more than three branches and moves to another branch after an empty result or adapter error. This is a lightweight bounded planner, not a general-purpose MCTS implementation.

Research responses are read incrementally with byte caps and parsed as HTML text, plain text, or Markdown; no graphical page rendering is needed for these retrievals. Memory snippets are source-labelled and treated as context rather than proof. Unreviewed hypotheses are not fed back as established facts. The local knowledge index remains lexical; a true embedding/pgvector semantic store is not included in this release.

Authentication hardening intentionally does **not** collect or recycle browser session cookies, impersonate aged accounts, or bypass CAPTCHAs/rate limits. If a provider offers an official API, use its documented authentication and limits. PostgreSQL support is optional through `DATABASE_URL`; this release does not assume a Supabase project or create a pgvector schema.

## Integrated patch review loop (v0.54.0)

The orchestrator can now call `review_proposal` after creating a proposal with `propose_patch`. Review is a bounded heuristic scan of added unified-diff lines and returns findings, target paths, a risk triage level, and explicit limitations. It does not edit files, run tests, or authorize application. Proposal verification remains separately gated, and patch application still requires an explicit operator confirmation. A low heuristic risk level is not proof of correctness or security.

## Specialist agents, bounded teams, and read-only tools (v0.53.0)

AURIX can persist named specialist profiles and create a small team for a task. Profiles are role/instruction configurations; they are not separate model weights or processes. Unless a future multi-provider configuration is added, all specialists use the configured AURIX provider.

```bash
# Create and list reusable specialist profiles
python -m aurix.cli --workspace . --agent-create api_security --agent-role security --agent-description "Review API trust boundaries" --json
python -m aurix.cli --workspace . --agent-list --json

# Delegate one task to a specific profile
python -m aurix.cli --workspace . --agent-run api_security --agent-task "Threat-model this API design" --json

# Automatically create architect, researcher, and reviewer profiles,
# run them independently, and ask a coordinator to synthesize their outputs
python -m aurix.cli --workspace . --agent-team --agent-task "Design an offline-first sync engine" --json
# Use sequential provider calls if your provider does not support concurrency
python -m aurix.cli --workspace . --agent-team --agent-team-sequential --agent-task "Review a migration plan" --json
# Limit concurrent specialist calls (1-4; default 3)
python -m aurix.cli --workspace . --agent-team --agent-team-workers 2 --agent-task "Design a retry strategy" --json
```

Available roles: `generalist`, `researcher`, `architect`, `coder`, `reviewer`, `tester`, `security`, `documenter`, and `optimizer`. The registry is stored at `.aurix/agents.db`, with a default maximum of 100 profiles. Names must be unique. Team creation is bounded to 2-4 specialists, and the default team uses three. Specialist calls run in parallel by default with at most four workers, or sequentially with `--agent-team-sequential`. Task-scoped profiles are removed after the run, while explicitly created named specialists persist. Each agent can request a small, role-scoped set of read-only tools: project inventory, bounded path listing, safe text-file reading (sensitive files and symlinks rejected), literal workspace search, local knowledge search, and Git status for selected review roles. When supported by the model, the agent requests tools through a strict JSON protocol; AURIX validates the role allowlist and arguments, allows at most three tool calls, then requests one final answer. Providers that return ordinary text continue to work without tools. There is no arbitrary shell, file writing, network access, recursive spawning, or automatic application of proposed changes. Tool outputs and specialist responses are untrusted data and must be checked before execution.


### Proposal integrity and audit trail (v0.55.0)

New patch proposals include a SHA-256 manifest in `.aurix/proposals/` and are checked before review or other proposal operations. A local `.aurix/audit.jsonl` records creation, review, verification, application and reversal events in a previous-hash chain. The chain detects modified events on subsequent appends, but is not an authenticated remote log: a local administrator can rewrite both the log and chain. Proposals created by older releases without a manifest are marked `legacy_unsealed`; they are not silently treated as sealed. Hashes establish content integrity, not that a patch is safe or correct.


### Digest-bound proposal audit gate (v0.56.0)

For higher-assurance patch application, run a combined audit with verification explicitly enabled:

```bash
python -m aurix.cli --workspace . --audit-proposal PROPOSAL_ID \
  --confirm-audit-verify --test-isolation docker --json
```

After the audit reports `audit_passed`, apply with both explicit confirmation and the optional gate:

```bash
python -m aurix.cli --workspace . --apply-proposal PROPOSAL_ID \
  --confirm-apply --require-audit-gate --json
```

The gate checks that the saved audit record refers to the exact current patch digest, that heuristic review reported low risk, and that verification passed. The primary checkout must still satisfy the existing Git cleanliness and patch preflight checks. Use a reviewed Docker image when executing untrusted tests; a disposable Git worktree alone is not an OS sandbox. Local audit JSON is not a remote immutable trust anchor and should not be treated as protection against a malicious local administrator.

### Dual-track proposal review (v0.57.0)

Combined audits now record two separate deterministic review tracks: security triage and correctness/robustness triage. Both are bound to the proposal SHA-256 digest. With `--require-audit-gate`, application requires schema-v3 evidence, both tracks reporting low heuristic risk, and successful verification of the same patch. Older audit records must be regenerated. The correctness track is deliberately conservative and may produce false positives; neither track proves correctness or security, and tests still need a reviewed execution boundary.

### Reproducible sandbox identity (v0.59.0)

For Docker-based proposal verification, AURIX now inspects the locally available operator-selected image, validates its immutable `sha256:` image ID, and starts the test container by that ID instead of reusing a mutable tag. Verification evidence includes that image ID plus a runtime fingerprint (Python version/implementation and OS platform fields); the evidence digest and schema-v5 audit gate bind these fields to the exact patch and base commit. Re-run the audit after upgrading because older evidence schemas do not satisfy the new gate.

This improves traceability, not perfect reproducibility or complete isolation. Docker still shares the host kernel, and the disposable worktree is mounted writable inside the container. Use an operator-reviewed image and a dedicated Docker daemon for untrusted test code. The `trusted` execution mode remains host execution, not a sandbox.

### Evidence-bound verification (v0.58.0)

Proposal verification records the exact patch SHA-256, base Git commit, test suite, isolation mode, baseline and post-patch test results, and regression classification. A canonical digest covers these evidence fields. With `--require-audit-gate`, application requires schema-v4 audit evidence bound to the current Git HEAD and the same proposal bytes, passing test results, and no detected introduced regression.

This protects against stale or accidentally modified evidence; it is not a signature or remote trust anchor. A local administrator who can rewrite the workspace can recompute local hashes. The default `trusted` test mode executes code on the host and is not a sandbox; use a dedicated, operator-reviewed Docker setup for stronger isolation.


### Transactional patch application (v0.60.0)

Applying a proposal now checks that the resulting tracked diff is exactly the reviewed target set. If integrity validation or audit-event persistence fails after application, AURIX attempts to reverse the exact proposal before returning an error. Recovery is deliberately conservative: if the exact inverse no longer applies, it does not overwrite unexpected edits and instead raises an urgent inspection error. This narrows partial-application risk but is not a filesystem transaction or protection against concurrent external writers.


## Automatic test selection (v0.61.0)

Proposal verification supports `--verify-suite auto`. AURIX only narrows pytest execution when every changed target has an explicit mapping in `.aurix/test-map.json`, for example:

```json
{
  "version": 1,
  "mappings": {
    "src/parser.py": ["tests/test_parser.py", "tests/test_parser_errors.py"],
    "tests/test_parser.py": ["tests/test_parser.py"]
  }
}
```

Every changed target must be mapped and every mapped test must be an existing regular Python file under `tests/`. If the file is missing, malformed, unsafe, or incomplete, AURIX falls back to the full pytest suite. The mapping is an operator-maintained assertion of test coverage, not proof that the selected tests cover every dependency. Selection metadata, including the SHA-256 digest of the mapping manifest when used, is included in verification evidence and the schema-v6 audit digest. The verifier rechecks the manifest after testing and rejects stale evidence if it changed.


## Verified recovery outcomes (v0.62.0)

Patch application rollback checks the tracked Git status after applying the exact inverse. Patch reversal also reports a transaction outcome and attempts to restore the pre-reversal state if audit-event persistence fails. If recovery cannot be verified safely, AURIX explicitly reports `manual_intervention_required`; it does not overwrite unexpected changes. This is conservative recovery, not a filesystem transaction and not protection against concurrent external writers.


## Concurrency-aware patch operations (v0.63.0)

AURIX serializes its own patch application and reversal operations with a per-workspace exclusive lock. The lock records the process ID and creation time; stale locks are not removed automatically because doing so without inspecting repository state could allow overlapping operations. Patch preflight rechecks Git HEAD and tracked-worktree cleanliness immediately before applying. Reversal similarly rechecks HEAD and tracked status. If HEAD changes during a mutation, AURIX refuses unsafe automatic recovery and reports that manual inspection is required. These controls coordinate AURIX instances and detect common races, but cannot prevent arbitrary external editors or Git processes from changing files between system calls.


## Evidence-bound review findings (v0.64.0)

Security and correctness findings now identify the exact proposal digest, unified-diff line, added-line SHA-256, hunk header, and resulting source line when available. The v7 audit gate validates these references against the current patch before allowing a proposal through the audit gate. This improves traceability and invalidates stale evidence; it does not turn heuristic static analysis into proof of correctness or security.


## Cycle-bound audit identity (v0.65.0)

Every audit now receives a fresh `audit_id`, while the verification execution gets its own `verification_id`. The verification evidence digest binds both identifiers along with the proposal digest, base commit, test selection, execution boundary, runtime fingerprint, baseline, and test result. Before application, the gate requires the audit and verification to belong to the same cycle; copied verification evidence from a different audit is rejected. The audit schema is v8, so existing audit records must be regenerated. These local identifiers improve consistency and replay resistance, but are not signatures or a remote trust anchor against an actor able to rewrite the local workspace.


## Target-state-bound application (v0.66.0)

Before audit, AURIX fingerprints each existing patch target and binds the canonical target-state digest to verification evidence. Applying an audited proposal requires the same target bytes and repeats that comparison immediately before mutation. This detects stale audits and many external edits between verification and application; it does not provide an OS-level atomic lock against arbitrary writers.


## Durable patch transaction journal (v0.67.0)

Patch application writes a fsynced per-proposal journal before mutation, records each verified transition, and marks completed or rolled-back transactions. An interrupted or malformed journal blocks retry for that proposal until an operator inspects the journal and repository state. This is crash-recovery evidence, not an automatic recovery mechanism or a guarantee against external writers.


## Read-only transaction recovery inspection (v0.68.0)

Run `aurix --workspace PATH --inspect-transactions --json` to inspect durable patch transaction journals. The report checks journal structure and proposal digests, and compares terminal transaction records with the current Git HEAD and tracked diff. It is strictly read-only: it does not remove locks, alter journal states, apply inverse patches, or declare an ambiguous transaction recovered. Treat `manual_intervention_required` as a stop signal and inspect the repository before further mutation. This reduces guesswork after interruption but is not a filesystem-wide lock against arbitrary concurrent writers.


## Read-only transaction recovery planning (v0.69.0)

Use `aurix --workspace . --plan-transaction-recovery --json` to create a read-only plan for transaction journals. It can propose an exact-patch rollback only when the recorded base commit, proposal digest, index state, target inventory, and Git reverse-apply check match. It does not execute recovery; ambiguous cases require manual intervention.


### Explicit transaction recovery (v0.70.0)

Inspect journals first with `aurix --workspace . --inspect-transactions --json`, then build a read-only plan with `aurix --workspace . --plan-transaction-recovery --json`. For a specifically reviewed `patch_applied` journal whose preconditions still hold, an operator may request exact inverse recovery with `aurix --workspace . --recover-transaction PROPOSAL_ID --confirm-recovery --json`. This operation refuses changed commits, staged changes, unexpected target diffs, altered proposals, and inverse patches that no longer apply. It does not recover ambiguous states automatically.


### Interrupted recovery reconciliation (v0.71.0)

- Read-only transaction inspection now distinguishes an exact applied patch, an apparently completed rollback with an unfinalized journal, and partial/external changes after interrupted recovery.
- The inspection reports suggested next steps but never edits the journal or files and never marks an ambiguous transaction as recovered.
- Added regression tests for crashes before and after inverse-patch mutation.


### Explicit interrupted-recovery finalization (v0.72.0)

When inspection shows that an interrupted rollback has already returned tracked files to the recorded base state, an operator can explicitly finalize only the journal after reviewing the report:

```bash
aurix --workspace . --inspect-transactions --json
aurix --workspace . --finalize-interrupted-recovery PROPOSAL_ID --confirm-recovery --json
```

Finalization does not modify source files. It requires a matching proposal digest, unchanged base commit, and clean tracked worktree/index; otherwise it refuses and leaves the journal for manual intervention. The operation lock coordinates AURIX processes only, not arbitrary external writers.


### Recovery-history integrity (v0.75.0)

Recovery history entries are linked by SHA-256 digests, including the previous entry hash. Explicit recovery and interrupted-recovery finalization validate the existing chain before mutating files or finalizing the journal. This detects edits to individual entries, but is not an authenticated log: a local actor able to rewrite the entire journal can recompute the chain.


### Verify recovery history

Run `aurix --workspace . --verify-recovery-history --json` to independently verify recovery-history hash chains without modifying transaction journals. Invalid records cause a non-zero exit status.


### External recovery-journal anchor (v0.75.0)

The local hash chain detects accidental or partial edits to recovery-history entries, but an actor who can rewrite a complete journal could recompute it. For stronger detection of journal edits, deletion, or additions, create a separate snapshot outside the workspace and verify against it:

```bash
aurix --workspace . --create-recovery-anchor ../aurix-recovery-anchor.json --confirm-create-recovery-anchor --json
aurix --workspace . --verify-recovery-history --recovery-anchor ../aurix-recovery-anchor.json --json
```

Creation is explicit, refuses to overwrite an existing anchor, and only snapshots journals whose recovery histories validate. Verification compares exact journal bytes and the set of journal names. Keep the anchor in separately protected storage for meaningful protection. This is an integrity snapshot, not a signed or remotely witnessed log; anyone able to modify both the workspace and anchor can replace the evidence. Refreshing requires deliberately choosing a new anchor path and reviewing the old evidence first.
### Recovery failure handling (v0.80.0)

AURIX tests two critical interruption boundaries: failure to persist recovery intent must not mutate source files; failure to persist the terminal journal after a verified rollback leaves a non-terminal journal that requires explicit, independent baseline verification before finalization. These are simulated failure tests, not a substitute for filesystem/power-loss testing on production storage.


AURIX v0.80.0 also includes a fault-injection regression test for an external edit that races rollback after the durable recovery intent. If the inverse patch leaves the tracked worktree dirty, recovery is not marked successful: the journal remains in `recovery_interrupted` for manual inspection. The operation lock coordinates AURIX processes only and cannot prevent independent editors from changing files.


### Recovery failure handling (v0.82.0)

AURIX v0.82.0 adds a regression test proving interrupted-recovery finalization refuses to mark rollback complete when the Git index contains staged changes, and confirms the journal and index are unchanged after refusal. Earlier v0.81.0 coverage tests a tracked-file edit arriving after inverse-patch application succeeds but before final repository-state verification. In that case the edit is preserved and the transaction remains `recovery_interrupted`; the journal is not marked `rolled_back`. Together with the earlier pre-application race test, this covers two separate timing windows. The operation lock coordinates AURIX processes only and cannot prevent arbitrary external editors from changing files.


### Workspace operation locking (v0.85.0)

The operation lock serializes AURIX-managed patch operations within one workspace. Regression tests verify a competing operation is rejected, the lock owner's record is preserved, the lock is removed by its owner on normal exit, and symlink lock paths are rejected without touching their targets. This lock does not coordinate arbitrary editors or external Git commands.


The lock is covered by a subprocess-level regression test and uses best-effort directory synchronization after creation and owner-verified removal. It coordinates AURIX processes only; external tools are not serialized.

### Inspecting an operation lock safely

Use `aurix --workspace PATH --inspect-operation-lock --json` to inspect the workspace operation lock without deleting or changing it. A reported PID status is advisory only; it does not prove that a lock is stale. Inspect repository and transaction state before any manual cleanup.


## Test-speed protocol

`benchmarks/test-speed/` holds the staged test-triage protocol (smoke 1k →
medium 5k → large 20k, early stop, hash-invalidated synthetic-corpus cache,
CPU-vs-wall verdicts). `INCONCLUSIVE_HOST` (host stall) retries the same
stage at most 3 times (pre-fixed cap); exhausted, it becomes the terminal
`INCONCLUSIVE_HOST_EXHAUSTED` with exit code 3 — a visible CI failure, never
an infinite retry or a pass/fail of the code. Triage never approves a gate.
Details: [benchmarks/test-speed/README.md](benchmarks/test-speed/README.md);
tests: `tests/test_test_speed_protocol.py`.

## Repository layout (normalized)

The Python package (`aurix/`), tests (`tests/`), project configuration, and CI workflow live at the repository root; the root working tree is the canonical development copy. Research and historical material lives under `research/` (experiments in `research/agent-harnesses/`, `research/coverage-study/`, and `research/patch-lm-lab/`; audit/recovery reports in `research/reports/`). `AURIX-backup-work/` and `AURIX-complete-backup-v0.85.0-2026-10-09.zip` remain at the repository root for now as recovery evidence and historical archives: they are large binary archives, and moving them under `research/` still requires a direct Git push (the API-based tooling used for this reorganization cannot relocate binary files). Nothing was deleted in the reorganization.

## Security and release status

AURIX is in active development (pre-1.0): review its proposed changes before applying them. The default `trusted` test mode executes code on the host and is not a sandbox. Research page retrieval rejects non-public destinations, pins each connection to a validated IP, preserves TLS hostname verification, disables redirects, rejects compressed responses, and bounds response buffering. Remote OpenAI-compatible endpoints must use HTTPS; plain HTTP is accepted only for loopback hosts. Response-cache fingerprints hash file contents within explicit byte budgets, while oversized files use a documented metadata-based fallback. Continue to use network egress controls when deploying.

## Survival and scale architecture (recorded 2026-12-14)

- Protocol/company separation: the protocol is independent; the company
  provides services on top of it, without the protocol depending on the
  company.
- Direct/P2P distribution of signed updates (verifiable, without
  depending on a single central server).
- Indistinguishable traffic as a design goal (never declared achieved
  without measurement).
- Edge load: processing on users' devices, with no central cost
  proportional to usage.

Public identity: the project presents itself publicly without exposing
the identity of the person responsible; the internal record stays
outside this repository. Existing Git history is not rewritten by this
decision.
