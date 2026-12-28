"""Verifiable self-correction: typed memory + sandbox + verifier.

Loop: propose candidate argv -> run in OS sandbox -> run objective
verifier argv in sandbox -> conclude only when verifier passes.
Every failure is recorded as negative knowledge keyed by
(task, version, config, attempt signature) so the same dead path is
never retried under the same version/config; a version/config change
reopens it deliberately.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence


def _hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                           default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class MemoryEntry:
    kind: str  # attempt | error | verdict | note
    content: str
    signature: str = ""


@dataclass
class TypedWorkingMemory:
    entries: list = field(default_factory=list)

    def add(self, kind: str, content: str, signature: str = "") -> None:
        if kind not in {"attempt", "error", "verdict", "note"}:
            raise ValueError(f"unknown memory kind: {kind}")
        self.entries.append(MemoryEntry(kind, str(content)[:4000],
                                        signature))

    def errors(self) -> list:
        return [e.content for e in self.entries if e.kind == "error"]


class NegativeKnowledge:
    """Failed paths, keyed by version/config so fixes can reopen."""

    def __init__(self) -> None:
        self._failed: dict = {}

    @staticmethod
    def key(task: str, version: str, config: Mapping,
            signature: str) -> str:
        return _hash({"task": task, "version": version,
                      "config": dict(config), "sig": signature})

    def record(self, task, version, config, signature, error) -> str:
        k = self.key(task, version, config, signature)
        self._failed[k] = str(error)[:1000]
        return k

    def known_failed(self, task, version, config, signature) -> bool:
        return self.key(task, version, config, signature) in self._failed

    def __len__(self) -> int:
        return len(self._failed)


@dataclass
class CorrectionOutcome:
    status: str  # verified | exhausted
    attempts: int
    skipped_known_failed: int
    memory: TypedWorkingMemory
    last_error: str = ""

    def as_dict(self) -> dict:
        return {"status": self.status, "attempts": self.attempts,
                "skipped_known_failed": self.skipped_known_failed,
                "last_error": self.last_error,
                "memory": [vars(e) for e in self.memory.entries]}


class SelfCorrectionLoop:
    """Conclude only on objective verifier pass in the sandbox.

    ``runner(argv) -> Mapping`` with ``ok``/``content``/``reason``
    (SandboxTool shape). ``propose(memory, last_error) -> argv|None``.
    """

    def __init__(self, *, runner: Callable[[Sequence[str]], Mapping],
                 verifier_argv: Sequence[str], version: str = "1",
                 config: Optional[Mapping] = None,
                 negative: Optional[NegativeKnowledge] = None,
                 max_attempts: int = 5) -> None:
        if not callable(runner):
            raise ValueError("runner must be callable")
        if not verifier_argv:
            raise ValueError("verifier_argv required: no objective "
                             "test, no conclusion")
        if int(max_attempts) < 1:
            raise ValueError("max_attempts must be >= 1")
        self.runner = runner
        self.verifier_argv = list(verifier_argv)
        self.version = str(version)
        self.config = dict(config or {})
        # Explicit None check: an empty NegativeKnowledge is falsy
        # via __len__, and `or` would discard the shared instance.
        self.negative = (negative if negative is not None
                         else NegativeKnowledge())
        self.max_attempts = int(max_attempts)

    def run(self, task: str,
            propose: Callable[[TypedWorkingMemory, str],
                              Optional[Sequence[str]]]
            ) -> CorrectionOutcome:
        memory = TypedWorkingMemory()
        attempts = skipped = 0
        last_error = ""
        while attempts < self.max_attempts:
            candidate = propose(memory, last_error)
            if not candidate:
                break
            argv = [str(a) for a in candidate]
            signature = _hash(argv)
            if self.negative.known_failed(task, self.version,
                                          self.config, signature):
                skipped += 1
                last_error = "known_failed_path_skipped"
                memory.add("note", last_error, signature)
                # A proposer stuck repeating a dead path exhausts.
                if skipped > self.max_attempts:
                    break
                continue
            attempts += 1
            memory.add("attempt", json.dumps(argv), signature)
            outcome = self.runner(argv)
            if not outcome.get("ok"):
                last_error = str(outcome.get("content")
                                 or outcome.get("reason") or "failed")
                memory.add("error", last_error, signature)
                self.negative.record(task, self.version, self.config,
                                     signature, last_error)
                continue
            verdict = self.runner(self.verifier_argv)
            if verdict.get("ok"):
                memory.add("verdict", "verifier_passed", signature)
                return CorrectionOutcome("verified", attempts, skipped,
                                         memory, "")
            last_error = str(verdict.get("content")
                             or verdict.get("reason")
                             or "verifier_failed")
            memory.add("error", last_error, signature)
            self.negative.record(task, self.version, self.config,
                                 signature, last_error)
        return CorrectionOutcome("exhausted", attempts, skipped,
                                 memory, last_error)
