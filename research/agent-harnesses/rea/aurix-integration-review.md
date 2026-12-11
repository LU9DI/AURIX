# REA integration: second-pass security and test review

- **Date:** 2026-10-12
- **Scope:** AURIX's REA CLI and stdio-MCP adapters plus their existing tests
- **Method:** read-only source inspection through pinned/current GitHub content; no REA binary or target artifact executed
- **Status:** findings are design/test gaps, not claims of a remotely exploitable vulnerability

## Source reviewed

- [`aurix/tools/rea.py`](https://github.com/LU9DI/AURIX/blob/main/aurix/tools/rea.py)
- [`aurix/tools/rea_mcp.py`](https://github.com/LU9DI/AURIX/blob/main/aurix/tools/rea_mcp.py)
- [`aurix/tools/workspace.py`](https://github.com/LU9DI/AURIX/blob/main/aurix/tools/workspace.py)
- [`tests/test_rea_integration.py`](https://github.com/LU9DI/AURIX/blob/main/tests/test_rea_integration.py)
- [`tests/test_rea_mcp.py`](https://github.com/LU9DI/AURIX/blob/main/tests/test_rea_mcp.py)
- [`tests/test_workspace.py`](https://github.com/LU9DI/AURIX/blob/main/tests/test_workspace.py)

## Positive controls observed

1. The CLI adapter uses argument arrays with `shell=False`, a reduced environment, timeouts, an allowlist for REA commands, query-length checks, and workspace path validation.
2. The MCP adapter starts `rea mcp` directly (not via a shell or package runner), requires a regular workspace-local file, and invokes only the `open_binary` and `binary_overview` tools after checking the advertised catalog.
3. `safe_path` rejects symlink components and verifies resolved workspace containment. Workspace reads additionally exclude sensitive files and ignored directories.
4. Existing tests cover basic static invocation, command allowlisting, path traversal, symlink rejection in the MCP path, timeout handling for the static CLI, and the expected MCP tool sequence.

## Findings and gaps

### R-01 — Output truncation is not a process-memory bound — mitigation implemented; residual verification remains

**Evidence (updated 2026-10-12):** `rea.py` now drains stdout and stderr on dedicated threads into bounded byte buffers and starts the child in a dedicated POSIX session, signaling its process group on output-budget breach, timeout, and forced cleanup. Non-POSIX platforms fall back to direct-child termination. `rea_mcp.py` now uses a bounded message queue and bounded `readline` calls, rejects oversized/truncated frames before JSON parsing, fails fast on malformed JSON-RPC, and stops reading if queue backpressure persists. On POSIX, the MCP process is launched in a dedicated session and protocol failure/shutdown signals its process group; non-POSIX platforms fall back to direct-child termination. Regression tests cover CLI output-budget termination and MCP over-limit frames. A POSIX integration test now launches a real parent process and descendant, then verifies that SIGTERM reaches the descendant for both the CLI and MCP process-group helpers.

**Impact:** the original unbounded-buffering design gap is mitigated for retained CLI output and MCP frame/queue sizes. This still does not establish a strict whole-process-tree memory bound: POSIX process-group cleanup has deterministic unit coverage but has not yet been tested against a real descendant tree; non-POSIX cleanup falls back to the direct child. Output budgets constrain retained output and trigger termination, but cannot guarantee the OS never briefly buffers data in pipes. The implementation uses character limits for MCP framing and a byte budget for CLI output. New real-process integration tests now flood both stdout and stderr and verify the retained buffers remain within configured caps and the child is reaped; a separate silent process test verifies timeout and reaping. No hostile REA binary or provider was run.

**Remaining remediation:** test timeout/termination races and MCP unsolicited-message/stderr flooding; test cleanup on each supported platform. POSIX descendant cleanup and CLI stdout/stderr flooding now have real-process integration coverage. Consider OS-level resource limits and process-group cleanup where supported.

**Priority:** medium for deployments where the REA executable/provider is not fully trusted; lower where it is a pinned, locally trusted binary. Do not describe this as a confirmed remote vulnerability.

### R-02 — The tests don't yet prove all failure/result contracts

Current tests exercise representative happy paths, CLI timeout and output-budget termination, real CLI stdout/stderr flooding with buffer-cap assertions and child reaping, real silent-process timeout/reaping, invalid JSON and nonzero exit results for both CLI entry points, MCP oversized/truncated frames, queue backpressure, bounded stderr retention under a real stderr flood, independent `open_binary`/`binary_overview` error results, stalled initialization, invalid provider rejection, a real stalled MCP server timeout/reap check, and real POSIX descendant signaling for both adapters. The inspected tests do not comprehensively assert:
- nonzero exit status and stderr truncation for both CLI methods;
- malformed JSON with exit status zero and nonzero;
- oversized stdout/stderr behavior;
- MCP repeated unsolicited lines and stderr flooding;
- invalid or unavailable REA provider identifiers at the MCP boundary;
- failure of `open_binary` versus failure of `binary_overview` independently.

**Recommended remediation:** add deterministic fake-process tests for these branches before refactoring output handling. Assert status, maximum returned lengths, process cleanup, and that no target execution is reported.

**Priority:** medium; these are assurance gaps, not individually confirmed bugs.

### R-04 — Invalid JSON from the bounded CLI runner raised an attribute error — fixed; regression-tested

**Evidence:** after switching the CLI adapter from `subprocess.run` to `_run_bounded`, the returned process result became a dictionary. Two invalid-JSON branches still accessed `completed.returncode` as an object attribute instead of `completed["returncode"]`, causing an `AttributeError` rather than returning the intended `invalid_output` status when the process exited successfully with non-JSON output.

**Remediation:** fixed both branches in commit [`7bd5126`](https://github.com/LU9DI/AURIX/commit/7bd51262f4813f2f9a42fd7144bb34500efc99f2) and added regression tests for both static JavaScript analysis and native investigation in [`8b40976`](https://github.com/LU9DI/AURIX/commit/8b40976be6f305171e818bed855da9ca9722b84d). CI runs for those commits passed: [fix](https://github.com/LU9DI/AURIX/actions/runs/38315732945) and [tests](https://github.com/LU9DI/AURIX/actions/runs/38315748052).

**Status:** fixed for the covered branches. The subsequent MCP frame-boundary and truncated-EOF regression suite passed in [CI run 38315797924](https://github.com/LU9DI/AURIX/actions/runs/38315797924), with 309 tests passing in 12.24 seconds. The preceding run also passed with 309 tests in [CI run 38315787568](https://github.com/LU9DI/AURIX/actions/runs/38315787568).

### R-05 — MCP stderr tail could be discarded entirely — fixed and CI-verified

**Evidence:** a new regression test that fed multiple stderr chunks larger than the configured cap showed that the previous trimming loop removed each entire chunk, potentially leaving an empty diagnostic tail instead of retaining the last configured number of characters.

**Remediation:** commit [`b484a2c`](https://github.com/LU9DI/AURIX/commit/b484a2c87488d99760e25ebae0e05a7d61361391) trims only the excess prefix from the oldest retained chunk and keeps the final bounded tail. The preceding test commit exposed the defect (315 passed, 1 failed): [CI run 38316369529](https://github.com/LU9DI/AURIX/actions/runs/38316369529). The corrective commit's CI run [38316401791](https://github.com/LU9DI/AURIX/actions/runs/38316401791) passed with 316 tests in 10.22 seconds.

**Status:** fixed and regression-tested; the preceding failure was useful evidence that the test catches the defect.

### R-03 — Static-analysis “read-only” is not an OS sandbox

The adapters do not launch the analyzed target application, which is a meaningful safeguard. However, they do execute the configured REA executable and, for native analysis, may invoke configured providers. The reduced environment and timeout do not by themselves constrain filesystem access, child processes, CPU, memory, or network access.

**Recommended remediation:** document the trust boundary accurately. For untrusted binaries or provider plugins, run REA in an external sandbox/container with explicit filesystem, network, CPU, memory, and process limits. Keep the workspace mounted read-only unless writes are an explicit requirement.

**Priority:** deployment-dependent; treat as an architecture boundary, not a code-level guarantee.

**Latest integration-test verification (2026-10-12):** commit [`66857a5`](https://github.com/LU9DI/AURIX/commit/66857a5ce8eb1e2de61fb46ddd73dda1c6c3ee75) passed [CI run 38320330529](https://github.com/LU9DI/AURIX/actions/runs/38320330529): compile, Ruff, and 323 tests passed in 8.84 seconds. This run also includes an end-to-end stalled MCP server test that verifies timeout status and confirms the server process is reaped. The new real-descendant test initially exposed a malformed subprocess fixture caused by double-escaped newlines; that test-fixture defect was corrected before this passing run. This verifies POSIX signal propagation in the test environment only; it does not establish equivalent behavior on Windows or a complete sandbox boundary.

## Suggested verification matrix

| Area | Case | Expected contract |
|---|---|---|
| CLI | exit 0 + valid JSON | completed, structured evidence |
| CLI | exit 0 + invalid/truncated JSON | invalid_output; bounded output |
| CLI | nonzero exit | failed; bounded stderr/output |
| CLI | timeout | timeout; bounded diagnostics; no false success |
| CLI | stdout/stderr exceeds budget | explicit limit status; child terminated; memory bounded |
| MCP | line exceeds protocol budget | protocol error; child stopped; no unbounded queue growth |
| MCP | initialize/list/call stalls | timeout and process cleanup |
| MCP | open or overview returns isError | failed result; no success claim |
| Path | traversal/absolute/symlink | rejected before process launch |
| Provider | malformed identifier | rejected before process launch |

## Next action

R-01 mitigation was committed on `main` in commits `95ffbd8`, `0360499`, `a27df16`, `d819ec3`, `75b16f4`, and related regression-test commits. The prior CI run at [`7e50db7`](https://github.com/LU9DI/AURIX/actions/runs/38315306950) passed. The latest CI run for commit [`35dc151`](https://github.com/LU9DI/AURIX/actions/runs/38316211545) passed (312 tests passed in 8.77 seconds). The preceding test run failed on a malformed newline fixture, which was corrected in `694e7de` and verified by the passing run. R-02 remains open for the failure cases listed above. Commits `7c0203e`, `7ddf96e`, `1938ff1`, and `7e18027` add MCP queue-backpressure handling, fail-fast malformed-JSON behavior, and POSIX process-group cleanup; the relevant MCP series passed CI. CLI process-group cleanup and nonzero-exit regression tests are in commits `51fc70a` and `a07f9fd`; their CI passed, including 315 tests in 12.50 seconds. The stderr-tail regression found a separate bug and its fix is pending CI as documented in R-05. R-03 remains a deployment/documentation boundary and must not be represented as solved by Python path validation alone.


**Additional real-process resource-bound verification (2026-10-12):** commit [`26a9831`](https://github.com/LU9DI/AURIX/commit/26a9831251df50b1a16b4007ba989dc619ae6fa5) passed [CI run 38322382715](https://github.com/LU9DI/AURIX/actions/runs/38322382715): compile and Ruff passed; 325 tests passed in 16.12 seconds. New integration tests run a real Python child that floods stdout and stderr, assert captured buffers stay within configured byte caps and the child is reaped, then run a separate silent child and assert timeout plus reaping. This validates the REA CLI runner in the POSIX CI environment, not all operating systems or a whole-system memory sandbox.


**MCP stderr-flood verification (2026-10-12):** commit [0a6110f](https://github.com/LU9DI/AURIX/commit/0a6110f5b943869a08412c21074f184d18fd1fba) passed [CI run 38322645892](https://github.com/LU9DI/AURIX/actions/runs/38322645892): compile, Ruff, and 326 tests passed in 14.76 seconds. A real child writes more than the configured stderr cap; the test waits for the reader to finish and confirms the retained tail is bounded and preserves the final sentinel. This is a POSIX CI verification, not cross-platform evidence.


**MCP response-correlation verification (2026-10-12):** commit [39744f5](https://github.com/LU9DI/AURIX/commit/39744f5dadc8281e0960c40a51d16f073d6144d9) passed [CI run 38322746664](https://github.com/LU9DI/AURIX/actions/runs/38322746664): compile and Ruff passed; 327 tests passed in 14.02 seconds. A protocol regression test feeds an unsolicited notification and a response with a mismatched ID before the matching response; the client ignores unrelated frames and returns only the result associated with the active request. This covers correlation correctness, while sustained unsolicited-message floods remain bounded by the queue/backpressure policy rather than exhaustively stress-tested in this case.

**MCP sustained unsolicited-flood verification (2026-12-11):** two real-process regression tests now cover the residual noted above. One server emits 500 unsolicited frames (alternating progress notifications and mismatched-ID responses, far beyond the 16-message reader queue) before the matching reply; the client returns only the matching result without triggering queue-full termination. A second server floods unsolicited notifications endlessly and never replies; the request hits its 1-second deadline with `TimeoutError`, the reader queue stays within its bound, and `close()` reaps the child and ends the reader thread. This closes the sustained unsolicited-message flood item from R-01/R-02 in the POSIX test environment. Timeout/termination races beyond this deadline path and non-POSIX cleanup remain unverified, and this is not a whole-process-tree memory bound.

**Descendant-after-parent-exit termination race (2026-12-11):** probing the remaining timeout/termination-race item found a real leak in the REA CLI bounded runner: when the direct child exited immediately while a descendant kept the inherited stdout/stderr pipes open, the deadline fired but the process group was only signaled if the direct child was still alive, so the descendant survived past the runner's return (reproduced with a real process: 5.01s elapsed, descendant still alive, no SIGTERM received). `_run_bounded` now signals the process group on timeout/output-limit regardless of the direct child's state and escalates to SIGKILL when drain threads stay blocked on the pipes (descendant ignoring SIGTERM). Two parametrized real-process regression tests cover the SIGTERM and SIGTERM-ignored descendant cases (both failed before the fix, pass after), and a third covers MCP `close()` escalating to SIGKILL against a SIGTERM-ignoring server. Remaining unverified: non-POSIX cleanup and OS-level resource limits; this is still not a whole-process-tree memory bound or a sandbox (R-03).
