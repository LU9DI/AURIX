"""Bounded lexical and optional embedding-assisted memory retrieval."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from itertools import islice
from typing import Any, Protocol

from aurix.memory.base import MemoryStore
from aurix.memory.pt_en import expand_query_text, pt_en_equivalents

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


class TextEmbedder(Protocol):
    """Small adapter contract for any local or remote text embedding engine."""

    def embed(self, text: str) -> Sequence[float]: ...


def _bounded_int(value: Any, *, label: str, low: int, high: int) -> int:
    # bool is an int subclass and int() would silently coerce "10"/1.9;
    # typed parameters must fail closed instead (clamping range is kept).
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    return max(low, min(value, high))


def _bounded_float(value: Any, *, label: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number between {low:g} and {high:g}")
    result = float(value)
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f"{label} must be between {low:g} and {high:g}")
    return result


def _tokens(value: str) -> list[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(value) if len(token) > 1]


def _vector(value: Sequence[float], *, label: str) -> tuple[float, ...]:
    # float() would silently coerce "12" -> (1.0, 2.0), True -> 1.0 and
    # "1.5" -> 1.5; a malformed embedder must fail closed, not rank on
    # coerced numbers (same rule as the typed parameters above).
    # set/frozenset too: unordered, so tuple() would scramble dimensions.
    # bytearray/memoryview are bytes-like: raw bytes would become dimensions.
    if isinstance(value, (str, bytes, bytearray, memoryview, Mapping, set, frozenset)):
        raise ValueError(f"{label} embedding must be a numeric sequence")
    # Bounded like the hash embedder (16-8192 dims): tuple(value) on a huge
    # or infinite iterable from a malformed embedder would hang/OOM before
    # any validation, defeating this module's bounded contract. islice
    # stops consumption one past the cap instead of materialising it all.
    try:
        items = tuple(islice(iter(value), 8193))
    except TypeError as exc:
        raise ValueError(f"{label} embedding must be a numeric sequence") from exc
    if len(items) > 8192:
        raise ValueError(f"{label} embedding must have at most 8192 dimensions")
    if any(isinstance(item, bool) or not isinstance(item, (int, float)) for item in items):
        raise ValueError(f"{label} embedding must be a numeric sequence")
    try:
        vector = tuple(float(item) for item in items)
    except OverflowError as exc:  # int too large for float: same fail-closed contract
        raise ValueError(f"{label} embedding must be non-empty and finite") from exc
    if not vector or any(not math.isfinite(item) for item in vector):
        raise ValueError(f"{label} embedding must be non-empty and finite")
    if not any(item != 0 for item in vector):
        raise ValueError(f"{label} embedding must not be a zero vector")
    return vector


def _chunks(content: str, chunk_chars: int) -> list[str]:
    """Split long content into overlapping word-boundary windows.

    A static embedder averages token vectors, so one relevant sentence inside
    a long record is diluted by every unrelated token. Scoring the best
    window instead of the whole record removes that dilution. Windows step
    by 3/4 of ``chunk_chars`` (25% overlap, so a fact straddling a boundary
    still appears whole in some window) and are capped at 64 per record to
    bound embedding work; content past the cap is not embedded.
    """
    if len(content) <= chunk_chars:
        return [content]
    step = max(1, chunk_chars - chunk_chars // 4)
    chunks: list[str] = []
    start = 0
    while start < len(content) and len(chunks) < 64:
        end = min(len(content), start + chunk_chars)
        if end < len(content):
            boundary = content.rfind(" ", start + step, end)
            if boundary > start:
                end = boundary
        chunks.append(content[start:end])
        if end >= len(content):
            break
        start += step
        boundary = content.find(" ", start)
        if 0 <= boundary < start + step:
            start = boundary + 1
    return chunks


def _cosine(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    if len(left) != len(right):
        raise ValueError("embedding dimensions do not match")
    # Scale by max |component| first (non-zero, checked in _vector): cosine
    # is scale-invariant, but squaring finite ~1e308 components overflows to
    # inf, making similarity NaN and the clamp below report a perfect 1.0.
    left_scale = max(abs(item) for item in left)
    right_scale = max(abs(item) for item in right)
    left = tuple(item / left_scale for item in left)
    right = tuple(item / right_scale for item in right)
    left_norm = math.sqrt(sum(item * item for item in left))
    right_norm = math.sqrt(sum(item * item for item in right))
    similarity = sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)
    # Map cosine [-1, 1] to [0, 1] so the hybrid score is easy to interpret.
    return max(0.0, min(1.0, (similarity + 1.0) / 2.0))


def retrieve_memories(
    store: MemoryStore,
    query: str,
    *,
    scope: str,
    limit: int = 10,
    candidate_limit: int = 100,
    max_content_chars: int = 4_000,
    embedder: TextEmbedder | None = None,
    lexical_weight: float = 0.65,
    min_score: float = 0.0,
    embed_chunk_chars: int | None = None,
    pt_en_expansion: bool = False,
    bm25: bool = False,
    bm25_k1: float = 1.5,
    bm25_b: float = 0.75,
) -> list[dict[str, Any]]:
    """Rank recent scoped records using lexical overlap, optionally blended with embeddings.

    With no embedder, ranking is deterministic and lexical. When an embedder is
    supplied, all candidates are scored semantically too, allowing relevant
    records with no shared tokens to be returned. The adapter is injected by
    the caller so AURIX does not require a specific embedding vendor/model.

    ``min_score`` drops results whose final relevance score is below it
    (default 0 keeps every ranked candidate, the historical behaviour).
    Hybrid mode otherwise returns the whole candidate set scored, including
    unrelated records, which pollutes the caller's context. The right cutoff
    depends on the embedder and ``lexical_weight`` — the mapped cosine puts
    unrelated pairs near 0.5 semantic score, so scores are not comparable
    across embedders; calibrate per embedder (see
    ``research/retrieval-quality/run_cutoff.py``) instead of trusting a
    universal default.

    ``embed_chunk_chars`` (opt-in, requires an embedder) scores each record
    by its best-matching overlapping window of about that many characters
    instead of embedding the whole record at once; ``semantic_chunks`` in
    the result reports how many windows were embedded. Default ``None``
    keeps the historical whole-record embedding. Max-pooling also raises
    scores of unrelated long records (more windows, more chances to match),
    so measure against negative queries before enabling it — see
    ``research/retrieval-quality/run_chunking.py``.

    ``pt_en_expansion`` (opt-in) matches each query token also against its
    deterministic PT->EN equivalents (aurix.memory.pt_en) and embeds the
    expanded query text, for Portuguese queries against English records.
    Default ``False`` keeps historical behaviour; measure before enabling
    (see ``research/retrieval-quality/run_realistic_pt_dict.py``).

    ``bm25`` (opt-in) replaces the coverage-fraction lexical score with
    BM25 (``bm25_k1``=1.5 term-frequency saturation, ``bm25_b``=0.75 length
    normalisation; tunable only with ``bm25=True`` so a real labelled
    corpus can sweep them via ``compare_rankings`` without code changes)
    over the bounded candidate set: rare terms weigh
    more (IDF), term frequency saturates, and long records are length-
    normalised. The raw score is divided by its theoretical maximum so
    ``lexical_score`` keeps the historical [0, 1.25] scale (phrase bonus
    included) and stays comparable for ``min_score``/hybrid blending; the
    unnormalised value is reported as ``bm25_score``. IDF is computed over
    candidates only, so scores shift with ``candidate_limit``/corpus —
    default ``False`` keeps historical behaviour; enable only after
    measuring on a real labelled corpus, not a synthetic one.

    A scope is a query filter, not an authorization boundary. Candidate search
    is bounded to recent records returned by the backend.
    """
    # Validate every parameter before touching the store/embedder, so a
    # malformed call fails closed with ValueError and no side effects.
    if not callable(getattr(store, "search", None)):
        raise ValueError("memory store must provide a callable search")
    if not isinstance(query, str):
        raise ValueError("memory query must be a string")
    # Bounded text, like the 8192-dim embedding cap: tokenising/phrase-
    # joining an unbounded query (or candidate content below) defeats the
    # bounded contract before any limit applies. Caps are generous vs
    # max_content_chars (<=20k output) and labelled-case queries (<=1k).
    if len(query) > 10_000:
        raise ValueError("memory query must be at most 10000 characters")
    query_tokens = list(dict.fromkeys(_tokens(query)))
    if not query_tokens:
        raise ValueError("memory query must contain at least one token of 2+ characters")
    if not isinstance(scope, str) or not scope.strip():
        raise ValueError("memory scope must not be empty")
    limit = _bounded_int(limit, label="limit", low=1, high=50)
    candidate_limit = max(
        limit, _bounded_int(candidate_limit, label="candidate_limit", low=1, high=500)
    )
    max_content_chars = _bounded_int(
        max_content_chars, label="max_content_chars", low=100, high=20_000
    )
    lexical_weight = _bounded_float(lexical_weight, label="lexical_weight", low=0.0, high=1.0)
    if embedder is not None and (lexical_weight <= 0.0 or lexical_weight >= 1.0):
        raise ValueError("hybrid retrieval requires lexical_weight strictly between 0 and 1")
    min_score = _bounded_float(min_score, label="min_score", low=0.0, high=1.25)
    if embedder is not None and not callable(getattr(embedder, "embed", None)):
        raise ValueError("embedder must provide a callable embed")
    if not isinstance(pt_en_expansion, bool):
        raise ValueError("pt_en_expansion must be a boolean")
    if not isinstance(bm25, bool):
        raise ValueError("bm25 must be a boolean")
    bm25_k1 = _bounded_float(bm25_k1, label="bm25_k1", low=0.0, high=3.0)
    bm25_b = _bounded_float(bm25_b, label="bm25_b", low=0.0, high=1.0)
    if not bm25 and (bm25_k1 != 1.5 or bm25_b != 0.75):
        raise ValueError("bm25_k1/bm25_b require bm25=True")
    if embed_chunk_chars is not None:
        if embedder is None:
            raise ValueError("embed_chunk_chars requires an embedder")
        if isinstance(embed_chunk_chars, bool) or not isinstance(embed_chunk_chars, int):
            raise ValueError("embed_chunk_chars must be an integer")
        if not 50 <= embed_chunk_chars <= 20_000:
            raise ValueError("embed_chunk_chars must be between 50 and 20000")

    candidates = store.search("", scope=scope, limit=candidate_limit)
    # The store is a pluggable backend: malformed or over-limit output must
    # fail loudly, not crash with AttributeError, silently coerce content,
    # leak another scope, or defeat the candidate bound (hybrid mode embeds
    # every candidate). Duplicate ids are deduped after ranking below.
    if isinstance(candidates, (str, bytes, Mapping)) or not isinstance(candidates, Sequence):
        raise ValueError("memory store search must return a sequence of records")
    if len(candidates) > candidate_limit:
        raise ValueError("memory store search returned over candidate_limit records")
    total_content_chars = 0
    for record in candidates:
        if not isinstance(record, Mapping):
            raise ValueError("each memory record must be a mapping")
        record_id = record.get("id")
        if isinstance(record_id, bool) or not isinstance(record_id, (int, str)):
            raise ValueError("each memory record id must be an integer or string")
        if not isinstance(record.get("content"), str):
            raise ValueError("each memory record content must be a string")
        # Per-record and aggregate caps checked before tokenising/embedding
        # any candidate: 500 candidates x unbounded content is a hang/OOM
        # from a malformed backend, however small the output limit is.
        if len(record["content"]) > 1_000_000:
            raise ValueError("each memory record content must be at most 1000000 characters")
        total_content_chars += len(record["content"])
        if total_content_chars > 10_000_000:
            raise ValueError("memory candidate content must total at most 10000000 characters")
        if "scope" in record and record["scope"] != scope:
            raise ValueError("memory store search returned a record outside the scope")
    query_set = set(query_tokens)
    query_phrase = " ".join(query_tokens)
    embed_query = expand_query_text(query, query_tokens) if pt_en_expansion else query
    query_vector = (
        _vector(embedder.embed(embed_query), label="query") if embedder is not None else None
    )
    equivalents = (
        {token: pt_en_equivalents(token) for token in query_tokens}
        if pt_en_expansion else {}
    )
    ranked: list[tuple[float, int, dict[str, Any]]] = []
    all_tokens = [_tokens(record["content"]) for record in candidates]
    # Sets/Counters once per candidate: df via list membership and tf via
    # list.count are O(query_tokens x candidates x doc_tokens) — within the
    # text caps (10k-char query, 500 candidates, 10M chars) that is billions
    # of comparisons from a malformed backend/query. Same df/tf values,
    # so scores and ranking are unchanged; only the cost is bounded.
    all_sets = [set(tokens) for tokens in all_tokens]
    all_counts = [Counter(tokens) for tokens in all_tokens] if bm25 else []
    bm25_idf: dict[str, float] = {}
    bm25_max = 0.0
    avgdl = 0.0
    if bm25 and all_tokens:
        avgdl = sum(len(t) for t in all_tokens) / len(all_tokens)
        for token in query_tokens:
            forms = (token, *equivalents.get(token, ()))
            df = sum(1 for s in all_sets if any(f in s for f in forms))
            bm25_idf[token] = math.log(1.0 + (len(all_tokens) - df + 0.5) / (df + 0.5))
        bm25_max = sum(bm25_idf.values()) * (bm25_k1 + 1.0)  # tf -> infinity

    for index, (record, content_tokens) in enumerate(zip(candidates, all_tokens)):
        content = record["content"]
        content_set = all_sets[index]
        matched = [
            token for token in query_tokens
            if token in content_set
            or any(eq in content_set for eq in equivalents.get(token, ()))
        ]
        bm25_raw = 0.0
        if bm25:
            if matched and avgdl > 0 and bm25_max > 0:
                for token in matched:
                    forms = (token, *equivalents.get(token, ()))
                    tf = sum(all_counts[index][f] for f in forms)
                    norm = 1.0 - bm25_b + bm25_b * len(content_tokens) / avgdl
                    bm25_raw += bm25_idf[token] * tf * (bm25_k1 + 1.0) / (tf + bm25_k1 * norm)
            lexical_score = bm25_raw / bm25_max if bm25_max > 0 else 0.0
        else:
            lexical_score = len(set(matched)) / len(query_set)
        normalized_content = " ".join(content_tokens)
        if matched and query_phrase in normalized_content:
            lexical_score += 0.25
        lexical_score = min(1.25, lexical_score)
        if embedder is None and not matched:
            continue

        item = dict(record)
        item["content"] = content[:max_content_chars]
        if len(content) > max_content_chars:
            item["content_truncated"] = True
        item["matched_terms"] = matched
        item["lexical_score"] = round(lexical_score, 4)
        if bm25:
            item["bm25_score"] = round(bm25_raw, 4)
        if embedder is None:
            score = lexical_score
            item["retrieval_mode"] = "lexical"
        else:
            assert query_vector is not None
            windows = _chunks(content, embed_chunk_chars) if embed_chunk_chars else [content]
            semantic_score = max(
                _cosine(query_vector, _vector(embedder.embed(window), label="document"))
                for window in windows
            )
            if embed_chunk_chars:
                item["semantic_chunks"] = len(windows)
            normalized_lexical_score = min(1.0, lexical_score / 1.25)
            score = (
                lexical_weight * normalized_lexical_score + (1.0 - lexical_weight) * semantic_score
            )
            item["semantic_score"] = round(semantic_score, 4)
            item["retrieval_mode"] = "hybrid"

        try:
            recency = int(record.get("id", 0))
        except (TypeError, ValueError):
            recency = 0
        item["relevance_score"] = round(score, 4)
        ranked.append((score, recency, item))

    ranked.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
    # Duplicate ids keep their best-ranked occurrence and must not occupy
    # limit slots (as in evaluate_retrieval); unique-id ranking unchanged.
    results: list[dict[str, Any]] = []
    seen_ids: set[int | str] = set()
    for score, _recency, item in ranked:
        if score < min_score or item["id"] in seen_ids:
            continue
        seen_ids.add(item["id"])
        results.append(item)
        if len(results) >= limit:
            break
    return results


def evaluate_retrieval(
    results: Sequence[dict[str, Any]], relevant_ids: set[int | str], *, k: int = 5
) -> dict[str, float | int]:
    """Calculate lightweight retrieval metrics against manually labeled relevant IDs.

    Duplicate ids count once, at first rank (as in
    aurix.evaluation.retrieval_quality); counting them per occurrence
    inflated recall above 1.0. Malformed input raises ValueError.
    """
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("k must be an integer at least 1")
    if isinstance(results, (str, bytes, Mapping)) or not isinstance(results, Sequence):
        raise ValueError("results must be a sequence of records")
    if isinstance(relevant_ids, (str, bytes, Mapping)) or not isinstance(
        relevant_ids, (set, frozenset, list, tuple)
    ):
        raise ValueError("relevant_ids must be a collection of ids")
    relevant = set()
    for rid in relevant_ids:
        if isinstance(rid, bool) or not isinstance(rid, (int, str)):
            raise ValueError("relevant_ids must be integer or string ids")
        relevant.add(rid)
    top: list[int | str] = []
    seen: set[int | str] = set()
    for raw_count, record in enumerate(results, start=1):
        if len(top) >= k:
            break
        if raw_count > 10_000:
            raise ValueError("results returned over 10000 records")
        if not isinstance(record, Mapping):
            raise ValueError("each result must be a mapping with an id")
        rid = record.get("id")
        if isinstance(rid, bool) or not isinstance(rid, (int, str)):
            raise ValueError("each result id must be an integer or string")
        if rid not in seen:
            seen.add(rid)
            top.append(rid)
    found = [index for index, rid in enumerate(top, start=1) if rid in relevant]
    relevant_found = len(found)
    precision = relevant_found / k
    recall = relevant_found / len(relevant) if relevant else 0.0
    reciprocal_rank = 1.0 / found[0] if found else 0.0
    return {
        f"precision_at_{k}": round(precision, 4),
        f"recall_at_{k}": round(recall, 4),
        "reciprocal_rank": round(reciprocal_rank, 4),
        "relevant_found": relevant_found,
        "relevant_total": len(relevant),
    }
