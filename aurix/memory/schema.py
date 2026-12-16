"""Validation helpers for evidence-aware memory records."""

from __future__ import annotations

import math
from typing import Any

MEMORY_KINDS = ("fact", "hypothesis", "decision", "test_result", "observation")


def validate_optional_scope(scope: str | None) -> str | None:
    """None means unscoped; anything else must be a non-empty string.

    Fail closed: an empty/blank/non-string scope used to be falsy-checked
    in search, silently widening a scoped query to every scope.
    """
    if scope is not None and (not isinstance(scope, str) or not scope.strip()):
        raise ValueError("memory scope must be a non-empty string or None")
    return scope


def validate_search_params(query: str, limit: int) -> int:
    """Validate search inputs; return limit clamped to 1..500 (historical)."""
    if not isinstance(query, str):
        raise ValueError("memory query must be a string")
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("memory limit must be an integer")
    return max(1, min(limit, 500))


def _json_value(value: Any, depth: int = 0) -> Any:
    """Return a JSON-shaped copy, rejecting values JSON cannot represent.

    Fail closed: NaN/Infinity used to be stored by SQLite as invalid JSON
    tokens (Postgres jsonb rejects them, so backends diverged), non-string
    keys were silently coerced (1 -> "1", True -> "true"), and bytes/set
    crashed add() with TypeError after validation had passed. Tuples keep
    their historical JSON behaviour and normalize to lists.
    """
    if depth > 100:
        raise ValueError("memory metadata is nested too deeply")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("memory metadata numbers must be finite")
        return value
    if isinstance(value, dict):
        normalized = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("memory metadata keys must be strings")
            normalized[key] = _json_value(item, depth + 1)
        return normalized
    if isinstance(value, (list, tuple)):
        return [_json_value(item, depth + 1) for item in value]
    raise ValueError("memory metadata must contain only JSON values")


def validate_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Copy metadata and validate reserved evidence fields without restricting custom keys."""
    if metadata is None:
        return {}
    if not isinstance(metadata, dict):
        raise ValueError("memory metadata must be a dictionary")
    normalized = _json_value(metadata)
    kind = normalized.get("kind")
    if kind is not None and kind not in MEMORY_KINDS:
        raise ValueError(f"memory kind must be one of: {', '.join(MEMORY_KINDS)}")
    confidence = normalized.get("confidence")
    if confidence is not None:
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ValueError("memory confidence must be a number between 0 and 1")
        if not 0 <= confidence <= 1:
            raise ValueError("memory confidence must be between 0 and 1")
        normalized["confidence"] = float(confidence)
    ttl = normalized.get("ttl_seconds")
    if ttl is not None and (
        isinstance(ttl, bool) or not isinstance(ttl, int) or not 1 <= ttl <= 315_360_000
    ):
        raise ValueError("memory ttl_seconds must be an integer between 1 and 315360000")
    source = normalized.get("source")
    if source is not None and (
        not isinstance(source, str) or not source.strip() or len(source) > 500
    ):
        raise ValueError("memory source must be a non-empty string of at most 500 characters")
    return normalized
