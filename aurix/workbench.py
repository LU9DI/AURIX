"""Product workbench: hybrid retrieval, working memory, guard, tools.

Marcos (2026-12-27): recuperação híbrida no produto, memória de
trabalho, segurança adversarial e contrato de ferramentas, ligados
num caminho só sobre o KnowledgeIndex real.

Honest limits: semantic ranking is an injected callable (the real
local e5 adapter in aurix.e5_local, fixture in tests) -- this module
never downloads a model and never claims e5 quality. Every result
carries the semantic status, so BM25-only degradation is explicit.
Retrieved evidence stays
"pendente"; absent detection is a declared limitation, not 95/95.
Document/tool/memory text is untrusted data: embedded orders are
stripped by instruction_guard before anything reaches a caller.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable, Iterable
from typing import Any

from aurix.instruction_guard import sanitize_page_content, wrap_tool_result
from aurix.knowledge import KnowledgeIndex, audit_citations
from aurix.retrieval_fusion import CONFIG, rrf_fuse, weight_e5

_PT = {"de", "a", "o", "que", "e", "do", "da", "em", "para", "com",
       "uma", "os", "no", "se", "na", "por", "mais", "como", "ao"}
_EN = {"the", "of", "and", "to", "in", "is", "for", "with", "on",
       "as", "by", "an", "be", "this", "that", "from", "or"}


def detect_lang(text: str) -> str | None:
    words = set(re.findall(r"[a-zà-ÿ]+", (text or "").casefold()))
    pt, en = len(words & _PT), len(words & _EN)
    if pt == en:
        return None
    return "pt" if pt > en else "en"


class HybridRetriever:
    """BM25 (KnowledgeIndex) + semantic ranking fused by frozen RRF.

    ``semantic`` receives (query, candidate_ids, limit) and returns
    citation_ids in rank order; it may also surface ids BM25 missed
    only if they resolve in the index. Without it, retrieval is
    BM25-only and says so (``mode``), never pretending hybrid.
    """

    def __init__(self, index: KnowledgeIndex,
                 semantic: Callable[..., Iterable[str]] | None = None,
                 corpus_lang: str | None = None,
                 semantic_status: dict | Callable[[], dict] | None = None):
        self.index = index
        self.semantic = semantic
        self.corpus_lang = corpus_lang
        self._semantic_status = semantic_status

    def semantic_status(self) -> dict[str, Any]:
        status = self._semantic_status
        if callable(status):
            status = status()
        if isinstance(status, dict):
            return dict(status)
        return {"available": self.semantic is not None,
                "ranker": "injected" if self.semantic else None}

    def search(self, query: str, *, limit: int = 5) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty text")
        limit = max(1, min(int(limit), 20))
        pool = self.index.search(query, limit=min(20, limit * 4))
        by_id = {h["citation_id"]: h for h in pool}
        bm25_ids = [h["citation_id"] for h in pool]
        qlang = detect_lang(query)
        mode, sem_ids = "bm25-only", []
        if self.semantic is not None:
            sem_ids = [c for c in self.semantic(query, list(bm25_ids),
                                                limit * 4)
                       if isinstance(c, str)]
            for cid in sem_ids:
                if cid not in by_id:
                    hit = self.index.resolve_citation(cid)
                    if hit is not None:
                        by_id[cid] = hit
            sem_ids = [c for c in sem_ids if c in by_id]
            mode = "hybrid-rrf" if sem_ids else "bm25-only"
        if mode == "hybrid-rrf":
            fused = rrf_fuse(bm25_ids, sem_ids, qlang, self.corpus_lang)
        else:
            fused = bm25_ids
        hits = []
        for rank, cid in enumerate(fused[:limit], 1):
            hit = dict(by_id[cid])
            clean = sanitize_page_content(hit.get("content", ""))
            hit["content"] = clean["content"]
            hit["rank"] = rank
            ev = dict(hit.get("evidence") or {})
            ev.update({"retriever": mode, "rank": rank,
                       "instructions_ignored": len(clean["flagged"]),
                       "absent_limitation": CONFIG.absent_limitation})
            hit["evidence"] = ev
            hit["instructions_ignored"] = len(clean["flagged"])
            hits.append(hit)
        return {"schema": "aurix.hybrid-retrieval/v1", "mode": mode,
                "semantic": self.semantic_status(),
                "query_lang": qlang, "corpus_lang": self.corpus_lang,
                "w_e5": weight_e5(qlang, self.corpus_lang),
                "config": {"same_lang_w_e5": CONFIG.same_lang_w_e5,
                           "cross_lang_w_e5": CONFIG.cross_lang_w_e5,
                           "k": CONFIG.k},
                "absent_limitation": CONFIG.absent_limitation,
                "hits": hits}

    def answer_audit(self, message: str, result: dict) -> dict:
        return audit_citations(message, result.get("hits", []))


class WorkingMemory:
    """Bounded, namespaced session memory with provenance.

    Entries keep citation ids; text is sanitized on write (embedded
    orders never stored as instructions). Capacity/TTL evict oldest
    first and count evictions. Snapshot is hash-sealed; restore
    refuses tampering. Namespaces isolate sessions/projects.
    """

    def __init__(self, namespace: str, *, capacity: int = 200,
                 ttl_s: float | None = None,
                 clock: Callable[[], float] = time.time):
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", namespace or ""):
            raise ValueError("namespace must be 1-64 safe chars")
        if not 1 <= capacity <= 10000:
            raise ValueError("capacity must be 1..10000")
        self.namespace, self.capacity, self.ttl_s = namespace, capacity, ttl_s
        self._clock = clock
        self._entries: list[dict[str, Any]] = []
        self.evicted = 0

    def _prune(self) -> None:
        if self.ttl_s is not None:
            now = self._clock()
            before = len(self._entries)
            self._entries = [e for e in self._entries
                             if now - e["ts"] <= self.ttl_s]
            self.evicted += before - len(self._entries)
        while len(self._entries) > self.capacity:
            self._entries.pop(0)
            self.evicted += 1

    def remember(self, text: str, *, citations: Iterable[str] = (),
                 kind: str = "note") -> dict[str, Any]:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text must be non-empty")
        clean = sanitize_page_content(text[:8000])
        entry = {"kind": str(kind)[:32], "text": clean["content"],
                 "citations": [c for c in citations
                               if isinstance(c, str)][:20],
                 "instructions_ignored": len(clean["flagged"]),
                 "ts": self._clock()}
        self._entries.append(entry)
        self._prune()
        return dict(entry)

    def recall(self, query: str = "", *, limit: int = 10) -> list[dict]:
        self._prune()
        terms = set(re.findall(r"[\w.-]{2,}", (query or "").casefold()))
        rows = self._entries
        if terms:
            rows = [e for e in rows
                    if terms & set(re.findall(r"[\w.-]{2,}",
                                              e["text"].casefold()))]
        return [dict(e) for e in rows[-max(1, min(limit, 100)):]]

    def snapshot(self) -> dict[str, Any]:
        self._prune()
        body = {"schema": "aurix.working-memory/v1",
                "namespace": self.namespace, "capacity": self.capacity,
                "ttl_s": self.ttl_s, "evicted": self.evicted,
                "entries": self._entries}
        digest = hashlib.sha256(json.dumps(
            body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        return {**body, "sha256": digest}

    @classmethod
    def restore(cls, snap: dict, *, clock=time.time) -> "WorkingMemory":
        if not isinstance(snap, dict) or \
                snap.get("schema") != "aurix.working-memory/v1":
            raise ValueError("unknown snapshot schema")
        body = {k: snap[k] for k in
                ("schema", "namespace", "capacity", "ttl_s",
                 "evicted", "entries")}
        digest = hashlib.sha256(json.dumps(
            body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if digest != snap.get("sha256"):
            raise ValueError("snapshot hash mismatch; refusing restore")
        mem = cls(snap["namespace"], capacity=snap["capacity"],
                  ttl_s=snap["ttl_s"], clock=clock)
        mem._entries = [dict(e) for e in snap["entries"]]
        mem.evicted = int(snap["evicted"])
        mem._prune()
        return mem


class ToolContract:
    """Registry of read-only tools under an explicit contract.

    Registration declares roles + argument schema (name -> type);
    execution validates both, refuses unknown args, wraps the result
    as untrusted data (guard) and audits counts only. No shell, no
    write tools: ``read_only`` must be True to register.
    """

    _TYPES = {"str": str, "int": int, "float": (int, float),
              "bool": bool, "list": list, "dict": dict}

    def __init__(self):
        self._tools: dict[str, dict[str, Any]] = {}
        self.audit: list[dict[str, Any]] = []

    def register(self, name: str, fn: Callable, *, roles: Iterable[str],
                 args: dict[str, str], read_only: bool = True) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name or ""):
            raise ValueError("tool name must be snake_case")
        if read_only is not True:
            raise ValueError("only read-only tools may register")
        if name in self._tools:
            raise ValueError(f"tool already registered: {name}")
        bad = set(args.values()) - set(self._TYPES)
        if bad:
            raise ValueError(f"unknown arg types: {sorted(bad)}")
        self._tools[name] = {"fn": fn, "roles": set(roles),
                             "args": dict(args)}

    def catalog(self, role: str) -> dict[str, dict[str, str]]:
        return {n: dict(t["args"]) for n, t in self._tools.items()
                if role in t["roles"]}

    def execute(self, role: str, name: str, arguments: Any) -> dict:
        tool = self._tools.get(name)
        if tool is None or role not in tool["roles"]:
            raise PermissionError(f"tool '{name}' not permitted for '{role}'")
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be a JSON object")
        unknown = set(arguments) - set(tool["args"])
        if unknown:
            raise ValueError(f"unsupported argument(s): {sorted(unknown)}")
        for key, value in arguments.items():
            want = self._TYPES[tool["args"][key]]
            if isinstance(value, bool) and want is not bool:
                raise ValueError(f"{key} must be {tool['args'][key]}")
            if not isinstance(value, want):
                raise ValueError(f"{key} must be {tool['args'][key]}")
        raw = tool["fn"](**arguments)
        text = raw if isinstance(raw, str) else json.dumps(
            raw, ensure_ascii=False, default=str)
        wrapped = wrap_tool_result(name, text)
        self.audit.append({"tool": name, "role": role,
                           "instructions_ignored":
                           wrapped["instructions_ignored"]})
        return {"tool": name, "status": "completed",
                "content": wrapped["content"],
                "instructions_ignored": wrapped["instructions_ignored"]}
