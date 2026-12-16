import json
import sqlite3
from pathlib import Path
from typing import Any

from aurix.memory.schema import (
    validate_metadata,
    validate_optional_scope,
    validate_search_params,
)


class SQLiteMemory:
    """Local memory store; only explicitly supplied records are persisted."""

    def __init__(self, path: str | Path = ".aurix/memory.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scope TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")

    def _connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def add(self, scope: str, content: str, metadata: dict[str, Any] | None = None) -> int:
        if (
            not isinstance(scope, str)
            or not isinstance(content, str)
            or not scope.strip()
            or not content.strip()
        ):
            raise ValueError("scope and content must be non-empty strings")
        metadata = validate_metadata(metadata)
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO memories(scope, content, metadata) VALUES (?, ?, ?)",
                (scope, content, json.dumps(metadata, ensure_ascii=False)),
            )
            return int(cur.lastrowid)

    def search(
        self, query: str, *, scope: str | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        limit = validate_search_params(query, limit)
        scope = validate_optional_scope(scope)
        terms = [t for t in query.lower().split() if len(t) > 1][:8]
        sql, params, clauses = "SELECT * FROM memories", [], []
        # TTL (docs/ARCHITECTURE.md: provenance/timestamp/scope/deletion):
        # expired records are invisible to search and removable via purge.
        clauses.append(
            "(json_extract(metadata, '$.ttl_seconds') IS NULL OR "
            "datetime(created_at, '+' || json_extract(metadata, '$.ttl_seconds') "
            "|| ' seconds') > datetime('now'))"
        )
        if scope is not None:
            clauses.append("scope = ?")
            params.append(scope)
        if terms:
            clauses.append("(" + " OR ".join("lower(content) LIKE ? ESCAPE '\\'" for _ in terms) + ")")
            params.extend("%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for term in terms)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": r["id"],
                "scope": r["scope"],
                "content": r["content"],
                "metadata": json.loads(r["metadata"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def purge_expired(self, *, scope: str | None = None) -> int:
        """Delete records whose ttl_seconds has elapsed; return the count."""
        scope = validate_optional_scope(scope)
        condition = (
            "json_extract(metadata, '$.ttl_seconds') IS NOT NULL AND "
            "datetime(created_at, '+' || json_extract(metadata, '$.ttl_seconds') "
            "|| ' seconds') <= datetime('now')"
        )
        with self._connect() as conn:
            cursor = conn.execute(
                f"DELETE FROM memories WHERE {condition}"
                if scope is None
                else f"DELETE FROM memories WHERE scope = ? AND {condition}",
                () if scope is None else (scope,),
            )
            return int(cursor.rowcount)

    def delete(self, memory_id: int, *, scope: str | None = None) -> bool:
        if isinstance(memory_id, bool) or not isinstance(memory_id, int) or memory_id < 1:
            raise ValueError("memory_id must be a positive integer")
        scope = validate_optional_scope(scope)
        with self._connect() as conn:
            if scope is None:
                cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            else:
                cursor = conn.execute(
                    "DELETE FROM memories WHERE id = ? AND scope = ?", (memory_id, scope)
                )
            return cursor.rowcount == 1

    def clear(self, *, scope: str | None = None) -> int:
        scope = validate_optional_scope(scope)
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM memories" if scope is None else "DELETE FROM memories WHERE scope = ?",
                () if scope is None else (scope,),
            )
            return int(cursor.rowcount)
