"""Bounded context, conservative response caching, and token-budget helpers."""

from __future__ import annotations

import hashlib
import os
import stat as _stat
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aurix.telemetry import estimate_tokens


def _is_regular(mode: int) -> bool:
    return _stat.S_ISREG(mode)


def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(value, maximum))


@dataclass(frozen=True)
class ContextBudget:
    max_input_tokens: int = 12_000
    reserve_tokens: int = 1_000

    @property
    def usable_tokens(self) -> int:
        return max(256, self.max_input_tokens - self.reserve_tokens)

    def fit(self, prompt: str, *, fixed_tokens: int = 0) -> tuple[str, bool]:
        """Keep task/header and newest evidence within the budget after fixed system tokens."""
        budget = max(256, self.usable_tokens - max(0, int(fixed_tokens)))
        if estimate_tokens(prompt) <= budget:
            return prompt, False
        # Keep the first section (task and initial context) and the most recent tool evidence.
        max_chars = budget * 4
        marker = "\n\n[Earlier context compacted to respect AURIX context budget]\n\n"
        head_budget = max(256, int((max_chars - len(marker)) * 0.42))
        tail_budget = max(256, max_chars - len(marker) - head_budget)
        compacted = prompt[:head_budget] + marker + prompt[-tail_budget:]
        while estimate_tokens(compacted) > budget and tail_budget > 256:
            tail_budget = max(256, int(tail_budget * 0.85))
            compacted = prompt[:head_budget] + marker + prompt[-tail_budget:]
        return compacted, True


class ResponseCache:
    """Small process-local LRU cache for terminal model responses only.

    Tool calls are never cached. The cache stores response text in memory only and uses a
    workspace fingerprint so edits to project files invalidate prior entries.
    """

    def __init__(self, max_entries: int = 128, ttl_seconds: int = 300) -> None:
        self.max_entries = max(1, min(int(max_entries), 2048))
        self.ttl_seconds = max(1, min(int(ttl_seconds), 86_400))
        self._items: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def workspace_fingerprint(workspace: Path) -> str:
        """Digest over (relative path, size, mtime_ns, content hash).

        Same value as the original sorted-rglob walk (v4 ciclo 26):
        ignored directories are pruned instead of enumerated (rglob
        listed all of .git on every call), paths stay strings, and
        candidate files are sorted by path-parts tuple, which is the
        order Path sorting produced. Caps, skip rules (symlinks and
        non-regular files), content hashing and the unreadable marker
        are unchanged.
        """
        digest = hashlib.sha256()
        count = 0
        hashed_bytes = 0
        max_file_hash_bytes = 2_000_000
        max_total_hash_bytes = 50_000_000
        ignored = {".git", ".aurix", "__pycache__", ".pytest_cache"}
        candidates: list[tuple[str, str]] = []
        if not os.path.isdir(workspace):
            # rglob on a missing path or a plain file yielded nothing.
            return digest.hexdigest()

        def _raise(error: OSError) -> None:
            raise error

        try:
            for current, directories, files in os.walk(
                workspace, topdown=True, onerror=_raise, followlinks=False
            ):
                directories[:] = [d for d in directories if d not in ignored]
                prefix = os.path.relpath(current, workspace)
                for name in files:
                    if name in ignored:
                        continue
                    rel = name if prefix == "." else f"{prefix}/{name}"
                    candidates.append((rel, os.path.join(current, name)))
        except OSError:
            digest.update(b"WORKSPACE_UNREADABLE")
            return digest.hexdigest()
        candidates.sort(key=lambda item: tuple(item[0].split("/")))
        for rel, full in candidates:
            try:
                info = os.lstat(full)
                if not _is_regular(info.st_mode):
                    continue
                digest.update(
                    f"{rel}\0{info.st_size}\0{info.st_mtime_ns}\n".encode()
                )
                if (
                    info.st_size <= max_file_hash_bytes
                    and hashed_bytes + info.st_size <= max_total_hash_bytes
                ):
                    with open(full, "rb") as stream:
                        content = stream.read(max_file_hash_bytes + 1)
                    if (
                        len(content) <= max_file_hash_bytes
                        and len(content) == info.st_size
                        and hashed_bytes + len(content) <= max_total_hash_bytes
                    ):
                        digest.update(hashlib.sha256(content).digest())
                        hashed_bytes += len(content)
                    else:
                        digest.update(b"CONTENT_HASH_SKIPPED")
                else:
                    digest.update(b"CONTENT_HASH_SKIPPED")
                count += 1
                if count >= 20_000:
                    digest.update(b"TRUNCATED")
                    break
            except OSError:
                continue
        return digest.hexdigest()

    def make_key(self, provider: Any, system: str, prompt: str, workspace: Path) -> str:
        identity = ":".join(
            (
                type(provider).__module__,
                type(provider).__qualname__,
                str(getattr(provider, "model", "")),
                str(getattr(provider, "base_url", "")),
            )
        )
        content = "\0".join(
            (identity, str(workspace), self.workspace_fingerprint(workspace), system, prompt)
        )
        return hashlib.sha256(content.encode("utf-8", errors="replace")).hexdigest()

    def get(self, key: str) -> str | None:
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if item is None or item[0] <= now:
                self._items.pop(key, None)
                self.misses += 1
                return None
            self._items.move_to_end(key)
            self.hits += 1
            return item[1]

    def put(self, key: str, response: str) -> None:
        with self._lock:
            self._items[key] = (time.monotonic() + self.ttl_seconds, response)
            self._items.move_to_end(key)
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)
