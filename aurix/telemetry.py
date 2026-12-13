"""Privacy-conscious JSONL telemetry for local AURIX runs.

Records metadata only; prompts and completions are deliberately never persisted.
"""

from __future__ import annotations

import json
import os
import stat
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


def estimate_tokens(text: str) -> int:
    """Cheap, language-agnostic rough estimate; not a tokenizer or billing figure."""
    return (len(text) + 3) // 4


class JSONLTelemetry:
    def __init__(self, path: str | Path | None = None) -> None:
        configured = path or os.getenv("AURIX_TELEMETRY_PATH", ".aurix/runs.jsonl")
        self.path = Path(configured)

    def record(self, event: dict[str, Any]) -> None:
        safe = dict(event)
        safe.setdefault("timestamp", datetime.now(UTC).isoformat())
        line = json.dumps(safe, ensure_ascii=False, separators=(",", ":"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
        with _LOCK:
            fd = os.open(self.path, flags, 0o600)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ValueError(f"telemetry path is not a regular file: {self.path}")
                with os.fdopen(fd, "a", encoding="utf-8") as stream:
                    fd = -1
                    stream.write(line + "\n")
            finally:
                if fd >= 0:
                    os.close(fd)
