"""Preemptive deadline: isolated worker process, real timeout, real kill.

The orchestrator's native deadline is cooperative: a synchronous
provider/tool already in flight cannot be interrupted, only discarded
on return.  This primitive complements it for callables that can run
in a child process: the callable runs in an isolated worker, and on
timeout the worker is terminated (SIGTERM), then killed (SIGKILL) if
it does not exit within the grace period.  Elapsed time, kill outcome
and the deadline-violation count are measured, never assumed.

Semantics mirror the cooperative deadline: a timeout of 0 never starts
the worker and counts no violation; a worker that starts before the
deadline and is cut off counts exactly one violation.  Side effects
the worker already performed (files written, requests sent) are NOT
undone by the kill -- preemption stops further work, it does not roll
back.  With the fork start method closures/state are copied into the
child (parent state is not mutated); with spawn the callable and its
arguments/result must be picklable.
"""

from __future__ import annotations

import math
import multiprocessing as mp
import queue as queue_module
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

DEFAULT_KILL_GRACE_SECONDS = 0.5


@dataclass(frozen=True)
class PreemptiveResult:
    status: str  # completed | timed_out | error | not_started
    value: Any = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    elapsed_seconds: float = 0.0
    timeout_seconds: float = 0.0
    deadline_violations: int = 0
    worker_pid: Optional[int] = None
    worker_exitcode: Optional[int] = None
    terminated: bool = False
    killed: bool = False


def _validate_timeout(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("timeout_seconds must be a finite number >= 0")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError("timeout_seconds must be a finite number >= 0")
    return value


def _worker_main(result_queue, fn, args, kwargs) -> None:
    try:
        value = fn(*args, **kwargs)
    except BaseException as exc:  # report, never die silently
        result_queue.put(("error", type(exc).__name__, str(exc)[:1000]))
    else:
        try:
            result_queue.put(("ok", value))
        except Exception as exc:  # unpicklable result
            result_queue.put(
                ("error", "UnpicklableResult", f"{type(exc).__name__}: {exc}"[:1000])
            )


def run_preemptive(
    fn: Callable,
    timeout_seconds: float,
    *,
    args: tuple = (),
    kwargs: Optional[dict] = None,
    kill_grace_seconds: float = DEFAULT_KILL_GRACE_SECONDS,
) -> PreemptiveResult:
    """Run ``fn(*args, **kwargs)`` in a worker; kill it on timeout."""
    timeout = _validate_timeout(timeout_seconds)
    grace = _validate_timeout(kill_grace_seconds)
    if timeout == 0:
        return PreemptiveResult(
            status="not_started", elapsed_seconds=0.0, timeout_seconds=0.0
        )
    ctx = mp.get_context("fork") if "fork" in mp.get_all_start_methods() \
        else mp.get_context()
    result_queue = ctx.Queue()
    worker = ctx.Process(
        target=_worker_main,
        args=(result_queue, fn, tuple(args), dict(kwargs or {})),
        daemon=True,
    )
    started = time.monotonic()
    worker.start()
    deadline = started + timeout
    outcome = None
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            outcome = result_queue.get(timeout=min(remaining, 0.05))
            break
        except queue_module.Empty:
            if not worker.is_alive():
                # Worker died without reporting (crash/killed externally).
                try:
                    outcome = result_queue.get(timeout=0.1)
                except queue_module.Empty:
                    outcome = (
                        "error", "WorkerDied",
                        f"worker exited with code {worker.exitcode} "
                        "without reporting a result",
                    )
                break
    terminated = killed = False
    if outcome is None:
        # Real preemption: SIGTERM, grace, then SIGKILL.  A worker that
        # ignores SIGTERM is still stopped inside the measured budget.
        if worker.is_alive():
            worker.terminate()
            terminated = True
            worker.join(grace)
        if worker.is_alive():
            worker.kill()
            killed = True
            worker.join(grace)
    else:
        worker.join(grace)
        if worker.is_alive():  # reported but lingering (e.g. threads)
            worker.terminate()
            terminated = True
            worker.join(grace)
            if worker.is_alive():
                worker.kill()
                killed = True
                worker.join(grace)
    elapsed = time.monotonic() - started
    exitcode = worker.exitcode
    pid = worker.pid
    worker.close()
    result_queue.close()
    result_queue.cancel_join_thread()
    if outcome is None:
        return PreemptiveResult(
            status="timed_out",
            elapsed_seconds=elapsed,
            timeout_seconds=timeout,
            deadline_violations=1,
            worker_pid=pid,
            worker_exitcode=exitcode,
            terminated=terminated,
            killed=killed,
        )
    if outcome[0] == "ok":
        return PreemptiveResult(
            status="completed",
            value=outcome[1],
            elapsed_seconds=elapsed,
            timeout_seconds=timeout,
            deadline_violations=0,
            worker_pid=pid,
            worker_exitcode=exitcode,
            terminated=terminated,
            killed=killed,
        )
    return PreemptiveResult(
        status="error",
        error_type=outcome[1],
        error_message=outcome[2],
        elapsed_seconds=elapsed,
        timeout_seconds=timeout,
        deadline_violations=0,
        worker_pid=pid,
        worker_exitcode=exitcode,
        terminated=terminated,
        killed=killed,
    )
