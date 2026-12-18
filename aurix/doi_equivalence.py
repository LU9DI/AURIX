"""Opt-in DOI equivalence rescue (resolver/anchor/encoding).

Gap: the same DOI is bare ``10.1590/synth-1abc``, anchored
``doi:10.1590/synth-1abc``, a resolver URL
``https://doi.org/10.1590/synth-1abc`` (legacy
``http://dx.doi.org/...``), or percent-encoded inside a URL
(``synth%2D1abc`` tokenises to ``synth``/``2d1abc``, sharing
no token with the document's ``1abc``).  Resolver/anchor
tokens empty the AND set against a bare-form document, and
encoding breaks the suffix token itself.  No queued slice
reads a DOI (ISBN refuses ``doi`` context).  Format
equivalence only; no resolver lookup.  Design, guards and
frozen synthetic gate: docs/DOI_EQUIVALENCE.md.  Default
byte-identical.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_MAX_UNITS = 2
_MAX_TRANSFORMS = 16
_UNIT_RE = re.compile(
    r"(?<![\w.\-/])"
    r"(?:https?://(?:dx\.)?doi\.org/"
    r"|(?:dx\.)?doi\.org/"
    r"|doi\s*:\s*|doi\s+)?"
    r"(?P<prefix>10\.\d{4,9})/(?P<suffix>[a-z0-9]"
    r"[a-z0-9\-._;()/:%,]*)")
_CONTEXT_REFUSE_RE = re.compile(
    r"\b(isbn|issn|cpf|cnpj|cep|telefone|celular|whatsapp"
    r"|placa|protocolo|pedido)\b")
_PLACEHOLDERS = {"example", "test", "placeholder", "123456"}
_DECODE_OK = set("-._~()/")
_FORM_PREFIXES = ("", "doi", "doi org", "https doi org",
                  "http doi org", "dx doi org",
                  "https dx doi org", "http dx doi org")


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def _canonical(match: re.Match) -> str | None:
    """Decoded lowercase DOI, or None if any guard refuses."""
    prefix = match.group("prefix")
    if len(set(prefix[3:])) == 1:
        return None  # placeholder registrant code
    suffix = match.group("suffix").rstrip(".,;:")
    decoded: list[str] = []
    i = 0
    while i < len(suffix):
        char = suffix[i]
        if char == "%":
            escape = suffix[i + 1:i + 3]
            if len(escape) != 2 or not all(
                    c in "0123456789abcdef" for c in escape):
                return None  # invalid percent-escape
            char = chr(int(escape, 16))
            if not (char.isalnum() and char.isascii()
                    or char in _DECODE_OK):
                return None  # escape outside allowed set
            i += 3
        else:
            i += 1
        decoded.append(char)
    suffix = "".join(decoded).rstrip(".,;:")
    if not 2 <= len(suffix) <= 80:
        return None
    if not suffix[0].isalnum() or ".." in suffix:
        return None
    if not re.fullmatch(r"[a-z0-9\-._;()/:]+", suffix):
        return None
    if suffix in _PLACEHOLDERS or len(set(suffix)) == 1:
        return None  # placeholder suffix
    return f"{prefix}/{suffix}"


def _forms(canonical: str) -> tuple[str, ...]:
    bare = " ".join(_tokens(canonical))
    forms = {f"{p} {bare}".strip() for p in _FORM_PREFIXES}
    prefix, suffix = canonical.split("/", 1)
    if "/" in suffix:  # %2F-encoded token form
        encoded = " ".join(_tokens(
            f"{prefix}/{suffix.replace('/', '%2f')}"))
        forms |= {encoded, f"doi {encoded}"}
    return tuple(sorted(forms,
                         key=lambda f: (len(f.split()), f)))


def equivalent_forms(doi: str) -> tuple[str, ...]:
    """Index-token forms of exactly the same DOI."""
    if not isinstance(doi, str):
        return ()
    match = _UNIT_RE.fullmatch(_fold(doi).strip())
    if match is None:
        return ()
    canonical = _canonical(match)
    return _forms(canonical) if canonical else ()


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    placeholders: dict[str, str] = {}

    def unit(match: re.Match) -> str:
        canonical = _canonical(match)
        if canonical is None:
            raise ValueError
        key = f"zx{len(placeholders)}zx"
        placeholders[key] = canonical
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    if re.search(r"\bdoi\b", collapsed):
        return None  # anchor/host without a valid unit
    if "://" in collapsed:
        return None  # non-DOI URL carrying a DOI-shaped path
    if re.search(r"\b10\.\d+/", collapsed):
        return None  # malformed DOI-shaped leftover
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-DOI rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed[0], parsed[1][:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(_tokens(query))
    options = [list(_forms(v)) for _s, _e, v in units]
    if any(len(alts) < 2 for alts in options):
        return ()
    out: list[str] = []
    for combo in itertools.product(*options):
        pieces, cursor = [], 0
        for (start, end, _v), form in zip(units, combo):
            pieces.extend(terms[cursor:start])
            pieces.append(form)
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


def search_doi_equivalence(index: Any, query: str, *,
                           limit: int = 10,
                           ranking: str = "current",
                           candidates: str = "relaxed"
                           ) -> list[dict[str, Any]]:
    """Baseline search with DOI equivalence rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "doi_equivalence": False,
                  "transformed_query": None} for hit in baseline]
    if candidates == "relaxed":
        if index.search(query, limit=1, ranking=ranking,
                        candidates="and"):
            return untouched
    elif baseline:
        return untouched
    rescued: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    for rewritten in transformed_queries(query):
        if index.vocabulary_report(rewritten)["oov_terms"]:
            continue
        for hit in index.search(rewritten, limit=100,
                                ranking=ranking, candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append({**hit,
                                "doi_equivalence": True,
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
    base_iter, fresh_iter = iter(untouched), iter(fresh[:budget])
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
