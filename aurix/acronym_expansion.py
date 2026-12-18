"""Opt-in corpus-learned acronym expansion over ``ContentIndex``.

Gap: a document defines ``Instituto Nacional do Seguro Social
(INSS)`` while another document (or the query) uses only the
acronym, or only the expanded form.  The AND set empties, the
relaxed fallback ranks by the remaining context term alone and
the exact document can fall out of the top-k.  No existing
opt-in covers this: typo rescue is edit distance, PT morphology
(#184) is inflection, numeric equivalence (#185) is values, and
no acronym/abbreviation handling exists in the index.  There is
NO external dictionary: the only definitions used are the ones
the indexed documents themselves declare, in parentheses, with
initials that match the acronym (PT stopwords such as ``do``
may sit between content words).

Design (opt-in only; ``ContentIndex.search`` and every default
are byte-identical -- this module runs only when a caller asks):

1. A query whose AND set is non-empty is returned untouched;
   a working query is never rewritten.
2. Definitions are learned per call from ``index.entries()``
   (title + body, bounded scan): ``Expansion Words (ACR)`` and
   ``ACR (Expansion Words)``, acronym 2..10 letters, raw form
   not lowercase, content-word initials exactly the acronym
   letters.  Nothing is invented from outside the corpus.
3. Ambiguity means no rescue: an acronym defined with two
   different expansions is never expanded, and an expansion
   claimed by two acronyms is never contracted.
4. A query acronym token may be replaced by its expansion
   tokens, and a contiguous expanded phrase in the query
   (with or without its stopwords) by the acronym token.
   The transformed query must produce a non-empty AND set.
5. Empty baseline: transformed AND hits are the rescue.
   Non-empty relaxed baseline: rescue hits are additive only,
   at most ``floor(limit * 3 / 10)`` slots intercalated B,B,R,
   so the baseline keeps the majority of slots and its order.
   Rescued hits carry ``acronym_expansion=True`` and the
   ``transformed_query`` for audit.

Bounded: at most 20 distinct query terms, at most 3 acronym
units, at most 16 transformed queries, definition scan capped
at 60k chars per entry and 4M chars total (canonical entry
order).  Known limitation: AND has no adjacency, so expansion
tokens scattered in one document can false-rescue; annotation
plus the slot cap bound the harm.  Evidence/gate:
docs/ACRONYM_EXPANSION.md; promotion needs a real consenting
corpus and Lucas's decision.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_PAREN_RE = re.compile(r"\(([^()]{2,80})\)")
_MAX_TERMS = 20
_MAX_UNITS = 3
_MAX_TRANSFORMS = 16
_MAX_ENTRY_CHARS = 60_000
_MAX_SCAN_CHARS = 4_000_000
_STOPWORDS = frozenset({
    "a", "ao", "aos", "as", "da", "das", "de", "do", "dos", "e",
    "em", "na", "nas", "no", "nos", "o", "os", "para", "pela",
    "pelo", "por",
})


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _acronym(raw: str) -> str | None:
    """Folded acronym if ``raw`` looks like one, else None."""
    raw = raw.strip()
    if not 2 <= len(raw) <= 10 or not raw.isalpha():
        return None
    if raw == raw.lower():
        return None  # a lowercase parenthetical is prose
    return _fold(raw)


def _expansion(words: list[str], acronym: str) -> tuple[str, ...] | None:
    """Folded expansion tokens if initials match ``acronym``.

    ``words`` are the raw candidate words in order; stopwords
    may appear between content words but not first or last.
    """
    folded = [_fold(w) for w in words]
    if not 2 <= len(folded) <= len(acronym) + 4:
        return None
    if folded[0] in _STOPWORDS or folded[-1] in _STOPWORDS:
        return None
    initials = "".join(w[0] for w in folded if w not in _STOPWORDS)
    if initials != acronym:
        return None
    return tuple(folded)


def _definitions(text: str) -> list[tuple[str, tuple[str, ...]]]:
    found = []
    for match in _PAREN_RE.finditer(text):
        inside = match.group(1).strip()
        acronym = _acronym(inside)
        if acronym is not None:
            # Expansion Words (ACR): shortest matching suffix
            # of the words immediately before the parenthesis.
            before = _TOKEN_RE.findall(text[:match.start()])[-12:]
            for start in range(len(before) - 1, -1, -1):
                expansion = _expansion(before[start:], acronym)
                if expansion is not None:
                    found.append((acronym, expansion))
                    break
            continue
        # ACR (Expansion Words)
        before = _TOKEN_RE.findall(text[:match.start()])
        if not before:
            continue
        acronym = _acronym(before[-1])
        if acronym is None:
            continue
        expansion = _expansion(_TOKEN_RE.findall(inside), acronym)
        if expansion is not None:
            found.append((acronym, expansion))
    return found


def learned_acronyms(index: Any) -> dict[str, tuple[str, ...]]:
    """Unambiguous acronym -> expansion tokens, from the index.

    Ambiguous acronyms (two different expansions declared in
    the corpus) are omitted: ambiguity means no rescue.
    """
    by_acronym: dict[str, set[tuple[str, ...]]] = {}
    scanned = 0
    for entry in index.entries():
        text = (entry["title"] + "\n" + entry["body"])
        text = text[:_MAX_ENTRY_CHARS]
        scanned += len(text)
        if scanned > _MAX_SCAN_CHARS:
            break
        for acronym, expansion in _definitions(text):
            by_acronym.setdefault(acronym, set()).add(expansion)
    return {acr: next(iter(exps))
            for acr, exps in sorted(by_acronym.items())
            if len(exps) == 1}


def _reverse(mapping: dict[str, tuple[str, ...]]
             ) -> dict[tuple[str, ...], str]:
    """Expansion phrase -> acronym, ambiguous phrases omitted.

    Both the declared phrase and its stopword-stripped form
    are keys, so a query may omit ``do``/``de``.
    """
    claims: dict[tuple[str, ...], set[str]] = {}
    for acronym, expansion in mapping.items():
        stripped = tuple(w for w in expansion
                         if w not in _STOPWORDS)
        for key in {expansion, stripped}:
            if len(key) >= 2:
                claims.setdefault(key, set()).add(acronym)
    return {key: next(iter(acrs)) for key, acrs in claims.items()
            if len(acrs) == 1}


def transformed_queries(index: Any, query: str) -> tuple[str, ...]:
    """Acronym/expansion rewrites of ``query``, original excluded.

    Deterministic order, at most ``_MAX_TRANSFORMS`` rewrites;
    ``()`` when no unambiguous unit is present.
    """
    mapping = learned_acronyms(index)
    if not mapping:
        return ()
    reverse = _reverse(mapping)
    terms = _tokens(query)
    units: list[tuple[int, int, str]] = []  # start, end, alt
    i = 0
    while i < len(terms) and len(units) < _MAX_UNITS:
        # Longest expanded phrase starting here wins.
        hit = None
        for length in range(min(10, len(terms) - i), 1, -1):
            phrase = tuple(terms[i:i + length])
            if phrase in reverse:
                hit = (i, i + length, reverse[phrase])
                break
        if hit is None and terms[i] in mapping:
            hit = (i, i + 1, " ".join(mapping[terms[i]]))
        if hit is None:
            i += 1
        else:
            units.append(hit)
            i = hit[1]
    if not units:
        return ()
    original = " ".join(terms)
    options = [[None, alt] for _s, _e, alt in units]
    out: list[str] = []
    for combo in itertools.product(*options):
        if all(choice is None for choice in combo):
            continue
        pieces, cursor = [], 0
        for (start, end, _alt), choice in zip(units, combo):
            pieces.extend(terms[cursor:start])
            pieces.append(choice if choice is not None
                          else " ".join(terms[start:end]))
            cursor = end
        pieces.extend(terms[cursor:])
        rewritten = " ".join(pieces)
        if rewritten != original and rewritten not in out:
            out.append(rewritten)
        if len(out) >= _MAX_TRANSFORMS:
            break
    return tuple(out)


def _validate(query: Any, limit: int, ranking: str,
              candidates: str) -> list[str]:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ("and", "relaxed"):
        raise ValueError("candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError("query must have at most 20 unique terms")
    return terms


def search_acronym_expansion(index: Any, query: str, *,
                             limit: int = 10,
                             ranking: str = "current",
                             candidates: str = "relaxed"
                             ) -> list[dict[str, Any]]:
    """Baseline search with acronym-expansion rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "acronym_expansion": False,
                  "transformed_query": None} for hit in baseline]
    if candidates == "relaxed":
        if index.search(query, limit=1, ranking=ranking,
                        candidates="and"):
            return untouched
    elif baseline:
        return untouched
    rescued: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    for rewritten in transformed_queries(index, query):
        report = index.vocabulary_report(rewritten)
        if report["oov_terms"]:
            continue
        for hit in index.search(rewritten, limit=100,
                                ranking=ranking, candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append({**hit, "acronym_expansion": True,
                                "transformed_query": rewritten})
    if not rescued:
        return untouched
    if not baseline:
        return rescued[:limit]
    budget = (limit * 3) // 10
    if budget == 0:
        return untouched
    base_keys = {(h["source"], h["id"]) for h in baseline}
    fresh = [h for h in rescued
             if (h["source"], h["id"]) not in base_keys]
    if not fresh:
        return untouched
    out: list[dict[str, Any]] = []
    base_iter = iter(untouched)
    fresh_iter = iter(fresh[:budget])
    while len(out) < limit:
        progressed = False
        for _ in range(2):
            hit = next(base_iter, None)
            if hit is not None and len(out) < limit:
                out.append(hit)
                progressed = True
        hit = next(fresh_iter, None)
        if hit is not None and len(out) < limit:
            out.append(hit)
            progressed = True
        if not progressed:
            break
    return out
