"""Local content index: Aurix contains/indexes/navigates content.

Vision (Lucas, corrected 2026-12-14): Aurix should contain, index
and navigate all content available on the internet -- not only
AEGIS content. AEGIS is one integrated surface/host embedding the
Aurix component, not the container or scope of the content. That
is the vision, not a current claim: this prototype indexes only
locally registered / peer-exchanged entries, fully offline, with
no fetch, discovery, or central service. Entries are untrusted
data. Manifests travel inside ``PeerEnvelope`` bodies between
explicitly configured peers; credential-shaped fields are refused
and imports are atomic (conflict -> nothing is imported).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_CREDENTIAL_KEYS = {
    "api_key", "apikey", "password", "passwd", "token", "secret",
    "authorization", "cookie", "cookies", "credential", "credentials",
}
_MAX_ENTRIES = 10000
_MAX_TITLE, _MAX_BODY, _MAX_LINKS = 500, 200000, 200
_ENTRY_KEYS = {"source", "id", "title", "body", "links"}


def _validate(source: Any, content_id: Any, title: Any, body: Any,
              links: Any) -> dict[str, Any]:
    if not isinstance(source, str) or not _ID_RE.fullmatch(source):
        raise ValueError("invalid content source")
    if not isinstance(content_id, str) or not _ID_RE.fullmatch(content_id):
        raise ValueError("invalid content id")
    if not isinstance(title, str) or len(title) > _MAX_TITLE:
        raise ValueError("content title must be text <= 500 chars")
    if not isinstance(body, str) or len(body) > _MAX_BODY:
        raise ValueError("content body must be text <= 200000 chars")
    if not isinstance(links, list) or len(links) > _MAX_LINKS or \
            not all(isinstance(x, str) and _ID_RE.fullmatch(x)
                    for x in links):
        raise ValueError("content links must be <= 200 local ids")
    return {"source": source, "id": content_id, "title": title,
            "body": body, "links": list(links)}


class ContentIndex:
    """Bounded multi-source index; search is local and offline."""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], dict[str, Any]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    def sources(self) -> list[str]:
        return sorted({source for source, _ in self._entries})

    def register(self, source: str, content_id: str, *, title: str,
                 body: str, links: list[str] | None = None) -> None:
        entry = _validate(source, content_id, title, body, links or [])
        key = (source, content_id)
        if key in self._entries:
            raise ValueError("duplicate content entry; refusing overwrite")
        if len(self._entries) >= _MAX_ENTRIES:
            raise ValueError("content index limit reached")
        self._entries[key] = entry

    def get(self, source: str, content_id: str) -> dict[str, Any] | None:
        entry = self._entries.get((source, content_id))
        return None if entry is None else {**entry,
                                           "links": list(entry["links"])}

    def entries(self) -> list[dict[str, Any]]:
        return [{**e, "links": list(e["links"])}
                for e in self._entries.values()]

    def search(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        """AND search; title hits rank above body hits, stable order."""
        if not isinstance(query, str):
            raise ValueError("query must be text")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an int in 1..100")
        terms = _TOKEN_RE.findall(query.lower())
        if not terms:
            return []
        scored: list[tuple[int, dict[str, Any]]] = []
        for entry in self._entries.values():
            title = Counter(_TOKEN_RE.findall(entry["title"].lower()))
            body = Counter(_TOKEN_RE.findall(entry["body"].lower()))
            if all(title[t] + body[t] > 0 for t in terms):
                score = sum(10 * title[t] + body[t] for t in terms)
                scored.append((score, entry))
        scored.sort(key=lambda pair: -pair[0])  # stable: insertion order
        return [{"source": e["source"], "id": e["id"],
                 "title": e["title"], "score": score}
                for score, e in scored[:limit]]

    def export_manifest(self) -> str:
        return json.dumps({"version": 1, "entries": self.entries()},
                          ensure_ascii=False, separators=(",", ":"))

    def import_manifest(self, manifest: str) -> int:
        """Atomic import; returns number of newly added entries."""
        if not isinstance(manifest, str) or len(manifest) > 12000:
            raise ValueError("manifest must be text <= 12000 chars "
                             "(one peer envelope body)")
        try:
            data = json.loads(manifest)
        except json.JSONDecodeError as exc:
            raise ValueError("manifest is not valid JSON") from exc
        if not isinstance(data, dict) or set(data) != {"version", "entries"} \
                or data["version"] != 1 \
                or not isinstance(data["entries"], list):
            raise ValueError("invalid manifest shape")
        staged: dict[tuple[str, str], dict[str, Any]] = {}
        for raw in data["entries"]:
            if not isinstance(raw, dict):
                raise ValueError("invalid manifest entry")
            if set(raw) & _CREDENTIAL_KEYS:
                raise ValueError("manifests never carry credentials")
            if set(raw) != _ENTRY_KEYS:
                raise ValueError("manifest entry has unknown/missing fields")
            entry = _validate(raw["source"], raw["id"], raw["title"],
                              raw["body"], raw["links"])
            key = (entry["source"], entry["id"])
            existing = staged.get(key, self._entries.get(key))
            if existing is not None and existing != entry:
                raise ValueError("manifest conflicts with indexed content; "
                                 "nothing imported")
            staged[key] = entry
        new = {k: v for k, v in staged.items() if k not in self._entries}
        if len(self._entries) + len(new) > _MAX_ENTRIES:
            raise ValueError("content index limit reached; nothing imported")
        self._entries.update(new)
        return len(new)
