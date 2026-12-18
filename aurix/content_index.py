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

import base64
import binascii
import hashlib
import heapq
import json
import math
import os
import pathlib
import re
import unicodedata
import zlib
from collections import Counter
from typing import Any

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_CREDENTIAL_KEYS = {
    "api_key", "apikey", "password", "passwd", "token", "secret",
    "authorization", "cookie", "cookies", "credential", "credentials",
}
_MAX_ENTRIES = 10000
# Hard ceiling for the explicit opt-in capacity below. The default
# bound is unchanged; a caller that knowingly indexes a larger local
# corpus (e.g. a public BEIR collection for one-shot measurement)
# may raise its own instance up to this ceiling, never beyond, and
# every import/load path of that instance honours the same bound.
_MAX_ENTRIES_CEILING = 200000
_MAX_TITLE, _MAX_BODY, _MAX_LINKS = 500, 200000, 200
_ENTRY_KEYS = {"source", "id", "title", "body", "links"}


def _tokens(text: str) -> list[str]:
    """Accent/case-folded tokens: 'navegacao' finds 'Navegação'."""
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _edit_distance_capped(a: str, b: str,
                          max_distance: int) -> int | None:
    """Levenshtein distance, or None once it exceeds the cap."""
    if a == b:
        return 0
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        row_min = i
        for j, cb in enumerate(b, start=1):
            current.append(min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + (ca != cb)))
            row_min = min(row_min, current[-1])
        if row_min > max_distance:
            return None
        previous = current
    distance = previous[-1]
    return distance if distance <= max_distance else None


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
    # Lone surrogates pass isinstance/len but explode later, in
    # fingerprint encoding -- after register/replace/import had
    # already mutated the index (partial, non-atomic).  Refuse
    # here, before any caller mutates anything (fault injection,
    # docs/FAULT_INJECTION.md).
    try:
        title.encode("utf-8")
        body.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(
            "content title/body must be valid Unicode text") from None
    return {"source": source, "id": content_id, "title": title,
            "body": body, "links": list(links)}


class ContentIndex:
    """Bounded multi-source index; search is local and offline."""

    def __init__(self, *, max_entries: int = _MAX_ENTRIES) -> None:
        if type(max_entries) is not int or not (
                1 <= max_entries <= _MAX_ENTRIES_CEILING):
            raise ValueError(
                "max_entries must be an int in "
                f"1..{_MAX_ENTRIES_CEILING}")
        self._max_entries = max_entries
        self._entries: dict[tuple[str, str], dict[str, Any]] = {}
        # Inverted index: term -> {key: score}; _seq is recency only
        self._postings: dict[str, dict[tuple[str, str], int]] = {}
        self._seq: dict[tuple[str, str], int] = {}
        # Next ingestion sequence; a counter, not max(_seq.values())
        # per register (that scan made bulk ingestion O(n^2)).
        # Monotonic values preserve the same relative order the old
        # max+1 rule produced, including after remove/replace.
        self._next_seq = 0
        self._lengths: dict[tuple[str, str], int] = {}
        # Content fingerprint per entry (None when tokenless), for
        # opt-in temporal dedupe at search time; see search().
        self._fingerprints: dict[tuple[str, str], str | None] = {}

    def _index_entry(self, entry: dict[str, Any]) -> None:
        key = (entry["source"], entry["id"])
        self._seq[key] = self._next_seq
        self._next_seq += 1
        scores: Counter = Counter()
        title_tokens = _tokens(entry["title"])
        body_tokens = _tokens(entry["body"])
        self._lengths[key] = len(title_tokens) + len(body_tokens)
        self._fingerprints[key] = (
            hashlib.sha256(
                (" ".join(title_tokens) + "\x00"
                 + " ".join(body_tokens)).encode()).hexdigest()
            if title_tokens or body_tokens else None)
        for t in title_tokens:
            scores[t] += 10
        for t in body_tokens:
            scores[t] += 1
        for term, score in scores.items():
            self._postings.setdefault(term, {})[key] = score

    def _clone(self) -> "ContentIndex":
        other = ContentIndex(max_entries=self._max_entries)
        for entry in self._entries.values():
            other.register(entry["source"], entry["id"],
                           title=entry["title"], body=entry["body"],
                           links=list(entry["links"]))
        return other

    def _absorb(self, other: "ContentIndex") -> None:
        (self._entries, self._postings, self._seq, self._lengths,
         self._fingerprints, self._next_seq) = (
            other._entries, other._postings, other._seq,
            other._lengths, other._fingerprints, other._next_seq)

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def max_entries(self) -> int:
        """This instance's entry bound (default 10000, opt-in)."""
        return self._max_entries

    def sources(self) -> list[str]:
        return sorted({source for source, _ in self._entries})

    def _live_df(self, term: str) -> int:
        """Document frequency over live entries only.

        Partial in-memory corruption can leave postings pointing
        at entries that no longer exist; those ghosts must not
        count as present, rank, or crash search (fault injection,
        docs/FAULT_INJECTION.md).  Uncorrupted indexes are
        unaffected: every posting key is a live entry.
        """
        return sum(1 for key in self._postings.get(term, {})
                   if key in self._entries)

    def register(self, source: str, content_id: str, *, title: str,
                 body: str, links: list[str] | None = None) -> None:
        entry = _validate(source, content_id, title, body, links or [])
        key = (source, content_id)
        if key in self._entries:
            raise ValueError("duplicate content entry; refusing overwrite")
        if len(self._entries) >= self._max_entries:
            raise ValueError("content index limit reached")
        self._entries[key] = entry
        self._index_entry(entry)

    def replace(self, source: str, content_id: str, *, title: str,
                body: str, links: list[str] | None = None) -> None:
        """Substitui entrada existente (supersessao decidida pelo
        chamador confiavel); ausente/invalida recusa sem mutar."""
        entry = _validate(source, content_id, title, body, links or [])
        key = (source, content_id)
        old = self._entries.get(key)
        if old is None:
            raise ValueError("cannot replace missing content entry")
        for term in set(_tokens(old["title"]) + _tokens(old["body"])):
            posting = self._postings.get(term, {})
            posting.pop(key, None)
            if not posting:
                self._postings.pop(term, None)
        self._entries[key] = entry
        self._index_entry(entry)

    def remove(self, source: str, content_id: str) -> None:
        """Remove entrada existente (revogacao decidida pelo
        chamador confiavel); ausente recusa sem mutar."""
        key = (source, content_id)
        old = self._entries.get(key)
        if old is None:
            raise ValueError("cannot remove missing content entry")
        for term in set(_tokens(old["title"]) + _tokens(old["body"])):
            posting = self._postings.get(term, {})
            posting.pop(key, None)
            if not posting:
                self._postings.pop(term, None)
        del self._entries[key]
        self._seq.pop(key, None)
        self._lengths.pop(key, None)
        self._fingerprints.pop(key, None)

    def get(self, source: str, content_id: str) -> dict[str, Any] | None:
        entry = self._entries.get((source, content_id))
        return None if entry is None else {**entry,
                                           "links": list(entry["links"])}

    def entries(self) -> list[dict[str, Any]]:
        # Canonical (source, id) order, not ingestion order: the
        # same entry set exports/saves byte-identically however it
        # was ingested (docs/PT_DETERMINISM.md).  Ingestion sequence
        # survives only where recency is the semantics (temporal
        # dedupe representative).
        return [{**self._entries[key],
                 "links": list(self._entries[key]["links"])}
                for key in sorted(self._entries)]

    def vocabulary_report(self, query: str) -> dict[str, Any]:
        """Which query terms exist in the index; invents nothing.

        Honest all-OOV handling: when no query term is in the
        vocabulary, ``search`` returns ``[]`` under every ranking
        and candidate mode -- no synonym/stemming expansion is
        invented to fill the gap. This report only names the
        situation so callers can distinguish it: ``empty_query``
        (no tokens), ``all_oov`` (no term present), ``some_oov``
        (some terms absent) or ``all_present``. Terms are the
        accent/case-folded unique tokens, in query order.
        """
        if not isinstance(query, str):
            raise ValueError("query must be text")
        terms = list(dict.fromkeys(_tokens(query)))
        present = [t for t in terms if self._live_df(t)]
        oov = [t for t in terms if not self._live_df(t)]
        if not terms:
            status = "empty_query"
        elif not present:
            status = "all_oov"
        elif oov:
            status = "some_oov"
        else:
            status = "all_present"
        return {
            "status": status,
            "terms": terms,
            "present_terms": present,
            "oov_terms": oov,
            "term_count": len(terms),
            "present_count": len(present),
            "oov_count": len(oov),
        }

    def suggest_terms(self, query: str, *,
                      limit: int = 3) -> dict[str, list[dict[str, Any]]]:
        """Did-you-mean for OOV terms, from the real vocabulary only.

        All-OOV queries are the measured residual bottleneck
        (14/200 holdout, 11/123 reserved; docs/BEIR_NFCORPUS_
        HOLDOUT.md) and ``search`` honestly returns ``[]`` for
        them. This helper does not change search or invent
        relevance: for each out-of-vocabulary term it lists the
        closest terms that actually exist in the index (bounded
        Levenshtein distance 1 for terms up to 4 chars, else 2),
        so a caller may show or apply a correction explicitly.
        Present terms are omitted; an OOV term with no close
        vocabulary term maps to ``[]``. Order is deterministic:
        distance, then document frequency (descending), then
        term. Bounded work: at most 20 unique query terms, terms
        over 64 chars get no suggestions, and candidates are
        pruned by length before any distance computation.
        """
        if not isinstance(query, str):
            raise ValueError("query must be text")
        if type(limit) is not int or not 1 <= limit <= 10:
            raise ValueError("limit must be an int in 1..10")
        terms = list(dict.fromkeys(_tokens(query)))
        if len(terms) > 20:
            raise ValueError("query must have at most 20 unique terms")
        suggestions: dict[str, list[dict[str, Any]]] = {}
        for term in terms:
            if self._live_df(term):
                continue
            if len(term) > 64:
                suggestions[term] = []
                continue
            max_distance = 1 if len(term) <= 4 else 2
            scored = []
            for candidate, posting in self._postings.items():
                if abs(len(candidate) - len(term)) > max_distance:
                    continue
                live_df = sum(1 for key in posting
                              if key in self._entries)
                if not live_df:
                    continue
                distance = _edit_distance_capped(
                    term, candidate, max_distance)
                if distance is not None:
                    scored.append((distance, -live_df, candidate))
            scored.sort()
            suggestions[term] = [
                {"term": candidate, "distance": distance,
                 "document_frequency": -neg_df}
                for distance, neg_df, candidate in scored[:limit]]
        return suggestions

    def search(self, query: str, *, limit: int = 20,
               ranking: str = "current",
               candidates: str = "relaxed",
               dedupe: str = "none",
               exclude: Any = None) -> list[dict[str, Any]]:
        """Search; title hits rank above body hits, stable order.

        Equal scores tie-break by canonical ``(source, id)``, so
        the same entry set returns byte-identical hits for every
        ingestion order and across executions (PT accents/case/
        NFC-NFD fold in ``_tokens``; docs/PT_DETERMINISM.md).
        The one recency-semantic exception is opt-in
        ``dedupe="temporal"`` below.

        Active baseline (promoted by Lucas, 2026-12-16):
        ``ranking="current"`` with ``candidates="relaxed"``.
        Only candidate generation was promoted; ``idf``/``bm25``
        ranking stays opt-in (bm25 did not pass its pre-registered
        ranking gate in isolation). A non-empty AND result is
        returned byte-identical to the historical behaviour, so
        the promotion changes only queries that used to return
        ``[]``; ``candidates="and"`` is the explicit escape hatch
        / rollback and the evaluation harness passes it wherever
        it measures the historical AND baselines.

        ``ranking="idf"`` is a measured, reversible experiment
        (rare terms weigh more; see docs/ARCHITECTURE.md): opt-in
        only, default ordering unchanged pending maintainer
        decision. Same result set either way, only order/score.
        ``ranking="bm25"`` (2026-12-16) adds the two pieces idf
        lacks -- term-frequency saturation and document-length
        normalisation (standard k1=1.2, b=0.75, not fixture-tuned;
        field-weighted tf as indexed, title x10) -- so a long
        repetitive document cannot win on raw repetition alone.
        Also opt-in only; promotion needs the same pre-registered
        real-corpus gate as idf (docs/RANKING_IDF_DECISION.md).

        ``candidates="relaxed"`` (2026-12-16; active baseline
        since Lucas's promotion decision the same day) attacks
        candidate generation, the measured bottleneck on the BEIR
        NFCorpus holdout (95/200 queries returned zero documents
        under AND; docs/BEIR_NFCORPUS_HOLDOUT.md): the AND result
        is returned unchanged whenever it is non-empty, and only
        an empty AND falls back to OR over the query terms present
        in the index (absent terms contribute nothing), scored by
        the chosen ranking. Majority terms (in over half the
        documents) are dropped from the fallback -- near-zero
        discrimination, unbounded union -- unless every present
        term is majority, in which case the rarest one is used,
        so the fallback is empty only when no query term exists
        in the index at all. Evidence (docs/BEIR_NFCORPUS_
        HOLDOUT.md, both sets spent, one-shot already executed,
        no new blind holdout claimed): bm25+relaxed nDCG@10
        0.2999 with 14/200 (7.0%) empty on the frozen holdout
        and 0.2505 with 11/123 (8.9%) empty on the reserved
        confirmation, against 47.5% / 56.1% empty under AND.
        The fallback is ranking-agnostic by construction: it
        only fills an empty AND, so under the active ``current``
        ranking it cannot regress a non-empty result or its
        P@10; the rescued-set quality under ``current`` (as
        opposed to the measured ``bm25``) is the accepted
        extrapolation of the promotion, to be measured on a
        future untouched corpus, never by re-tuning on the
        spent NFCorpus sets.

        ``dedupe="temporal"`` (2026-12-16, opt-in only, default
        ``"none"`` byte-identical to before) collapses exact
        content copies -- same accent/case-folded title+body
        token sequence, however many sources/ids re-ingested
        them over time -- into one result slot, so copies cannot
        flood the top-k and push distinct documents out. The
        representative is the most recently registered copy
        (highest ingestion sequence; a ``replace`` re-stamps
        it), placed at the group's best rank, and carries
        ``duplicates_suppressed`` (exact count) plus
        ``suppressed_ids`` (``source/id``, oldest first, capped
        at 20). Freed slots are filled from deeper candidates.
        Nothing is deleted or merged in the index: every copy
        stays registered, exportable and removable, and the
        default search still returns all of them. Near-duplicates
        (edited versions, same title different body) are NOT
        collapsed -- only identical normalized content is, so a
        changed version always keeps its own slot. Evidence is
        synthetic/offline only (docs/TEMPORAL_DEDUPE.md);
        promotion to default needs a pre-registered gate on an
        untouched real corpus, never the spent BEIR sets.

        ``exclude`` (2026-12-17, opt-in only, default ``None``
        byte-identical) removes ``(source, id)`` keys from the
        candidate set BEFORE the empty-AND check: if exclusion
        empties the AND set under ``candidates="relaxed"``, the
        OR fallback runs (excluding those keys too) instead of
        returning a sole hit the caller then deletes post-hoc
        into ``[]`` -- the ArguAna self-document anomaly
        (docs/EXCLUDE_BEFORE_RELAXED.md).  Remaining AND hits
        are returned unchanged apart from the excluded keys;
        ``candidates="and"`` never falls back.
        """
        if not isinstance(query, str):
            raise ValueError("query must be text")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an int in 1..100")
        if ranking not in ("current", "idf", "bm25"):
            raise ValueError(
                "ranking must be 'current', 'idf' or 'bm25'")
        if candidates not in ("and", "relaxed"):
            raise ValueError(
                "candidates must be 'and' or 'relaxed'")
        if dedupe not in ("none", "temporal"):
            raise ValueError(
                "dedupe must be 'none' or 'temporal'")
        excluded = self._validate_exclude(exclude)
        # Without dedupe only the first ``limit`` hits are ever
        # returned, so selection is bounded to that top-k (exact:
        # same hits, scores and tie order as sorting everything);
        # dedupe may need deeper candidates to refill freed slots.
        ranked = self._ranked(
            query, ranking=ranking, candidates=candidates,
            exclude=excluded,
            top=None if dedupe == "temporal" else limit)
        if dedupe == "temporal":
            return self._temporal_dedupe(ranked, limit=limit)
        return ranked[:limit]

    @staticmethod
    def _validate_exclude(exclude: Any) -> frozenset:
        if exclude is None:
            return frozenset()
        try:
            pairs = list(exclude)
        except TypeError:
            raise ValueError(
                "exclude must be an iterable of (source, id) pairs"
            ) from None
        if len(pairs) > 1000 or any(
                not isinstance(pair, (tuple, list))
                or len(pair) != 2
                or not all(isinstance(part, str) for part in pair)
                for pair in pairs):
            raise ValueError(
                "exclude must be at most 1000 (source, id) pairs")
        return frozenset((pair[0], pair[1]) for pair in pairs)

    def _ranked(self, query, *, ranking, candidates,
                exclude=frozenset(), top=None):
        """Ranked candidates; ``top`` bounds selection exactly.

        ``top=None`` returns the full list (dedupe refill). A
        positive ``top`` returns precisely the first ``top`` hits
        of that full list via ``heapq.nsmallest`` -- O(candidates
        log top) instead of sorting and materialising every hit
        only to slice ``limit <= 100`` of them away.
        """
        terms = _tokens(query)
        if not terms:
            return []
        postings = [self._postings.get(t, {}) for t in terms]
        if any(not p for p in postings):
            if candidates == "relaxed":
                return self._relaxed_fallback(
                    postings, ranking=ranking, exclude=exclude,
                    top=top)
            return []
        keys = set(min(postings, key=len))
        for p in postings:
            keys &= set(p)
        keys -= exclude
        keys = {k for k in keys if k in self._entries}
        if not keys and candidates == "relaxed":
            return self._relaxed_fallback(
                postings, ranking=ranking, exclude=exclude, top=top)
        if ranking in ("idf", "bm25"):
            n = len(self._entries)
            # BM25-style idf (standard, not fixture-tuned).
            weights = []
            for p in postings:
                df = sum(1 for k in p if k in self._entries)
                weights.append(math.log(1 + (n - df + 0.5)
                                        / (df + 0.5)))
            if ranking == "idf":
                raw = ((round(sum(w * (1 + math.log(p[k]))
                                   for w, p in zip(weights, postings)), 4),
                        k) for k in keys)
            else:
                avgdl = (sum(self._lengths.values()) / n) if n else 0.0
                k1, b = 1.2, 0.75
                def bm25(k):
                    norm = k1 * (1 - b + b * self._lengths.get(k, 0)
                                 / avgdl) if avgdl else k1
                    return round(sum(
                        w * p[k] * (k1 + 1) / (p[k] + norm)
                        for w, p in zip(weights, postings)), 4)
                raw = ((bm25(k), k) for k in keys)
        else:
            raw = ((sum(p[k] for p in postings), k) for k in keys)
        # Tie-break is the canonical (source, id) key, never the
        # ingestion sequence: equal scores order identically for
        # every ingestion order.  Scores/ranking are unchanged;
        # only equal-score order is canonicalised.
        if top is None:
            scored = sorted(raw, key=lambda x: (-x[0], x[1]))
        else:
            scored = heapq.nsmallest(
                top, raw, key=lambda x: (-x[0], x[1]))
        return [{"source": k[0], "id": k[1],
                 "title": self._entries[k]["title"], "score": score}
                for score, k in scored]

    def _relaxed_fallback(self, postings, *, ranking,
                          exclude=frozenset(), top=None):
        """OR over present terms, only reached when AND is empty.

        Scores accumulate posting by posting (missing terms add
        0), with the same per-term formula as the AND path for
        each ranking, so a document matching more/rarer terms
        wins under idf/bm25 exactly as it would under AND.
        """
        n = len(self._entries)
        present = [(p, sum(1 for k in p if k in self._entries))
                   for p in postings if p]
        present = [(p, df) for p, df in present if df]
        if not present or not n:
            return []
        capped = [p for p, df in present if df * 2 <= n]
        if not capped:
            capped = [min(present, key=lambda pd: pd[1])[0]]
        scores: dict[tuple[str, str], float] = {}
        if ranking == "current":
            for p in capped:
                for k, score in p.items():
                    if k in exclude or k not in self._entries:
                        continue
                    scores[k] = scores.get(k, 0) + score
        elif ranking == "idf":
            for p in capped:
                df = sum(1 for k in p if k in self._entries)
                weight = math.log(1 + (n - df + 0.5) / (df + 0.5))
                for k, score in p.items():
                    if k in exclude or k not in self._entries:
                        continue
                    scores[k] = scores.get(k, 0.0) + weight * (
                        1 + math.log(score))
        else:  # bm25, same k1/b as the AND path
            avgdl = sum(self._lengths.values()) / n
            k1, b = 1.2, 0.75
            norms: dict[tuple[str, str], float] = {}
            for p in capped:
                df = sum(1 for k in p if k in self._entries)
                weight = math.log(1 + (n - df + 0.5) / (df + 0.5))
                for k, score in p.items():
                    if k in exclude or k not in self._entries:
                        continue
                    norm = norms.get(k)
                    if norm is None:
                        norm = k1 * (1 - b + b
                                     * self._lengths.get(k, 0)
                                     / avgdl) if avgdl else k1
                        norms[k] = norm
                    scores[k] = scores.get(k, 0.0) + weight * score \
                        * (k1 + 1) / (score + norm)
        # Score accumulation still visits the whole OR union (a
        # document may match several terms); only the final
        # selection/materialisation is bounded when ``top`` set.
        if ranking == "current":
            def key(kv):
                return (-kv[1], kv[0])
            ranked = (sorted(scores.items(), key=key) if top is None
                      else heapq.nsmallest(top, scores.items(),
                                           key=key))
            hits = [(score, k) for k, score in ranked]
        else:
            def key(kv):
                return (-round(kv[1], 4), kv[0])
            ranked = (sorted(scores.items(), key=key) if top is None
                      else heapq.nsmallest(top, scores.items(),
                                           key=key))
            hits = [(round(score, 4), k) for k, score in ranked]
        return [{"source": k[0], "id": k[1],
                 "title": self._entries[k]["title"], "score": score}
                for score, k in hits]

    def _temporal_dedupe(self, ranked, *, limit):
        """Collapse exact-content copies; newest copy represents.

        Groups keep first-occurrence (best) rank; members are
        ordered by ingestion sequence, so the representative is
        the last registered copy and ``suppressed_ids`` reads
        oldest first. Tokenless entries never group together.
        """
        groups: dict[Any, list[dict[str, Any]]] = {}
        for hit in ranked:
            key = (hit["source"], hit["id"])
            fingerprint = self._fingerprints.get(key)
            group_key = fingerprint if fingerprint else key
            groups.setdefault(group_key, []).append(hit)
        out = []
        for members in groups.values():
            if len(out) >= limit:
                break
            members.sort(
                key=lambda h: self._seq[(h["source"], h["id"])])
            representative = dict(members[-1])
            representative["duplicates_suppressed"] = len(members) - 1
            representative["suppressed_ids"] = [
                f"{h['source']}/{h['id']}" for h in members[:-1]][:20]
            out.append(representative)
        return out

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
        if len(self._entries) + len(new) > self._max_entries:
            raise ValueError("content index limit reached; nothing imported")
        for entry in new.values():
            self._entries[(entry["source"], entry["id"])] = entry
            self._index_entry(entry)
        return len(new)

    # -- replica frames: compressed, checksummed, channel-agnostic --
    # Interface only (stdlib zlib/base64/sha256); no code shared with
    # Zion/HPSI/AEGIS. One frame fits one peer envelope (<=12000).
    _FRAME_PAYLOAD = 8000
    _MAX_DECOMPRESSED = 32_000_000

    def export_frames(self) -> list[str]:
        raw = json.dumps({"version": 1, "entries": self.entries()},
                         ensure_ascii=False,
                         separators=(",", ":")).encode()
        payload = base64.b64encode(zlib.compress(raw, 9)).decode()
        chunks = [payload[i:i + self._FRAME_PAYLOAD]
                  for i in range(0, len(payload), self._FRAME_PAYLOAD)] or [""]
        digest = hashlib.sha256(raw).hexdigest()
        return [json.dumps(
            {"v": 1, "kind": "aurix-frame", "id": digest[:16],
             "seq": i, "total": len(chunks), "sha256": digest,
             "payload": chunk}, separators=(",", ":"))
            for i, chunk in enumerate(chunks)]

    def import_frames(self, frames: Any) -> int:
        """Atomic: any bad/missing/corrupt frame imports nothing."""
        if not isinstance(frames, list) or not frames or len(frames) > 1000:
            raise ValueError("frames must be a list of 1..1000")
        parsed = []
        for frame in frames:
            if not isinstance(frame, str) or len(frame) > 12000:
                raise ValueError("frame must be text <= 12000 chars")
            try:
                data = json.loads(frame)
            except json.JSONDecodeError as exc:
                raise ValueError("frame is not valid JSON") from exc
            if not isinstance(data, dict) or set(data) != {
                    "v", "kind", "id", "seq", "total", "sha256", "payload"} \
                    or data["v"] != 1 or data["kind"] != "aurix-frame" \
                    or type(data["seq"]) is not int \
                    or type(data["total"]) is not int \
                    or not isinstance(data["payload"], str) \
                    or not isinstance(data["sha256"], str):
                raise ValueError("invalid frame shape")
            parsed.append(data)
        first = parsed[0]
        if len(parsed) != first["total"] or any(
                d["id"] != first["id"] or d["total"] != first["total"]
                or d["sha256"] != first["sha256"] for d in parsed) \
                or sorted(d["seq"] for d in parsed) != list(range(first["total"])):
            raise ValueError("incomplete or mixed frame set; nothing imported")
        payload = "".join(d["payload"]
                           for d in sorted(parsed, key=lambda d: d["seq"]))
        try:
            compressed = base64.b64decode(payload, validate=True)
            obj = zlib.decompressobj()
            raw = obj.decompress(compressed, self._MAX_DECOMPRESSED + 1)
            if obj.unconsumed_tail:
                raise ValueError('frame too large; nothing imported')
        except (binascii.Error, zlib.error, ValueError) as exc:
            raise ValueError("corrupt frame payload; nothing imported") from exc
        if len(raw) > self._MAX_DECOMPRESSED or \
                hashlib.sha256(raw).hexdigest() != first["sha256"]:
            raise ValueError("frame checksum mismatch; nothing imported")
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("frame content is not valid JSON") from exc
        if not isinstance(data, dict) or set(data) != {"version", "entries"} \
                or data["version"] != 1 \
                or not isinstance(data["entries"], list):
            raise ValueError("invalid frame content shape")
        staged = self._clone()
        added = 0
        for raw_entry in data["entries"]:
            chunk = json.dumps({"version": 1, "entries": [raw_entry]},
                               ensure_ascii=False)
            if len(chunk) > 12000:
                # Large single entry: validate/register directly on clone.
                if not isinstance(raw_entry, dict) or \
                        set(raw_entry) & _CREDENTIAL_KEYS or \
                        set(raw_entry) != _ENTRY_KEYS:
                    raise ValueError("invalid frame entry")
                entry = _validate(raw_entry["source"], raw_entry["id"],
                                  raw_entry["title"], raw_entry["body"],
                                  raw_entry["links"])
                key = (entry["source"], entry["id"])
                existing = staged._entries.get(key)
                if existing is not None and existing != entry:
                    raise ValueError("frame conflicts; nothing imported")
                if existing is None:
                    staged.register(entry["source"], entry["id"],
                                    title=entry["title"], body=entry["body"],
                                    links=entry["links"])
                    added += 1
            else:
                added += staged.import_manifest(chunk)
        self._absorb(staged)
        return added


    # -- offline persistence: local file, atomic, checksummed --
    _MAX_FILE = 32_000_000

    @staticmethod
    def _digest(entries: list[dict[str, Any]]) -> str:
        canonical = json.dumps(entries, ensure_ascii=False,
                               sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def save_to(self, path: Any) -> int:
        """Persist the index to a local file (tmp + atomic replace),
        so offline content survives a host restart. Returns count."""
        target = pathlib.Path(path)
        entries = self.entries()
        payload = json.dumps(
            {"version": 1, "kind": "aurix-index",
             "sha256": self._digest(entries), "entries": entries},
            ensure_ascii=False, separators=(",", ":"))
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.parent / f".{target.name}.tmp"
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, target)
        return len(entries)

    def load_from(self, path: Any) -> int:
        """Replace this index from a saved file, atomically: any
        corrupt/tampered/credential-bearing file changes nothing."""
        raw = pathlib.Path(path).read_bytes()
        if len(raw) > self._MAX_FILE:
            raise ValueError("index file too large; nothing loaded")
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("index file is not valid JSON") from exc
        if not isinstance(data, dict) or set(data) != {
                "version", "kind", "sha256", "entries"} \
                or data["version"] != 1 or data["kind"] != "aurix-index" \
                or not isinstance(data["sha256"], str) \
                or not isinstance(data["entries"], list) \
                or len(data["entries"]) > self._max_entries:
            raise ValueError("invalid index file shape; nothing loaded")
        staged = ContentIndex(max_entries=self._max_entries)
        for item in data["entries"]:
            if not isinstance(item, dict):
                raise ValueError("invalid index entry; nothing loaded")
            if set(item) & _CREDENTIAL_KEYS:
                raise ValueError("index files never carry credentials")
            if set(item) != _ENTRY_KEYS:
                raise ValueError("index entry has unknown/missing fields")
            entry = _validate(item["source"], item["id"], item["title"],
                              item["body"], item["links"])
            staged.register(entry["source"], entry["id"],
                            title=entry["title"], body=entry["body"],
                            links=entry["links"])  # duplicate -> refuse
        # Current files digest the canonical entries() order;
        # pre-canonicalisation files digested ingestion order, so
        # also accept the digest of the stored list as-is.  Either
        # way the checksum still binds the exact stored content.
        if data["sha256"] not in (self._digest(staged.entries()),
                                  self._digest(data["entries"])):
            raise ValueError("index checksum mismatch; nothing loaded")
        self._absorb(staged)
        return len(staged)
