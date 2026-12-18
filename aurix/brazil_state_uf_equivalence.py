"""Opt-in PT-BR Brazil state name <-> UF equivalence rescue.

Gap: ``governo sao paulo`` and ``governo sp`` (likewise
minas gerais/mg, rio grande do sul/rs, ...) name the
same federative unit with no shared unit token, so the
AND set empties against a text written the other way.
An administrative context token is mandatory; city
senses, excluded ambiguous units (para/pa, sergipe/se,
tocantins/to) and demonyms are refused, never snapped.
Closed declared table (24 of 27 units).
Design, guards and frozen synthetic gate:
docs/BRAZIL_STATE_UF_EQUIVALENCE.md.
Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: unit -> index-token forms.
_FORMS: dict[str, tuple[tuple[str, ...], ...]] = {
    "acre": (("acre",), ("ac",)),
    "alagoas": (("alagoas",), ("al",)),
    "amapa": (("amapa",), ("ap",)),
    "amazonas": (("amazonas",), ("am",)),
    "bahia": (("bahia",), ("ba",)),
    "ceara": (("ceara",), ("ce",)),
    "distrito federal": (("distrito", "federal"), ("df",)),
    "espirito santo": (("espirito", "santo"), ("es",)),
    "goias": (("goias",), ("go",)),
    "maranhao": (("maranhao",), ("ma",)),
    "mato grosso": (("mato", "grosso"), ("mt",)),
    "mato grosso do sul": (
        ("mato", "grosso", "do", "sul"), ("ms",)),
    "minas gerais": (("minas", "gerais"), ("mg",)),
    "paraiba": (("paraiba",), ("pb",)),
    "parana": (("parana",), ("pr",)),
    "pernambuco": (("pernambuco",), ("pe",)),
    "piaui": (("piaui",), ("pi",)),
    "rio de janeiro": (("rio", "de", "janeiro"), ("rj",)),
    "rio grande do norte": (
        ("rio", "grande", "do", "norte"), ("rn",)),
    "rio grande do sul": (
        ("rio", "grande", "do", "sul"), ("rs",)),
    "rondonia": (("rondonia",), ("ro",)),
    "roraima": (("roraima",), ("rr",)),
    "santa catarina": (("santa", "catarina"), ("sc",)),
    "sao paulo": (("sao", "paulo"), ("sp",)),
}
_CONTEXT = frozenset({
    "estado", "uf", "governo", "secretaria",
    "assembleia", "governador", "tribunal", "fazenda"})
# City/street senses, excluded ambiguous units and
# demonyms: refuse outright, never snap.
_GUARD_WORDS = frozenset({
    "cidade", "prefeitura", "prefeito", "bairro",
    "rua", "avenida", "municipio",
    "para", "pa", "sergipe", "se", "tocantins", "to",
    "paulista", "mineiro", "carioca", "baiano",
    "gaucho"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _spans(tokens: list[str]):
    """Non-overlapping (start, end, unit, form) hits.

    Longest form wins where forms overlap (``mato
    grosso do sul`` over ``mato grosso``)."""
    raw = []
    for unit, forms in _FORMS.items():
        for form in forms:
            for i in range(len(tokens) - len(form) + 1):
                if tuple(tokens[i:i + len(form)]) == form:
                    raw.append((i, i + len(form),
                                unit, form))
    raw.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    kept = []
    for hit in raw:
        if any(hit[0] < k[1] and k[0] < hit[1]
               for k in kept):
            continue
        kept.append(hit)
    return sorted(kept)


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str, tuple] | None:
    """(terms w/ placeholder span, unit, form)."""
    tokens = _tokens(query)
    if _GUARD_WORDS.intersection(tokens):
        return None
    if require_context and not _CONTEXT.intersection(tokens):
        return None  # no admin context: untouched
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one unit per query
    start, end, unit, form = hits[0]
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    rest = [t for t in terms if t != "zx0zx"]
    if any(any(c.isdigit() for c in t) for t in rest):
        return None  # leftover number: refuse outright
    return terms, unit, form


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same federative unit.

    A bare form without context is accepted here (the
    caller asserts it is the unit); query parsing in
    ``transformed_queries`` enforces the context and
    guard rules.
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f) for f in _FORMS[parsed[1]])


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent state/UF rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, unit, matched = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[unit]:
        if form == matched:
            continue
        rewritten = " ".join(
            terms[:start] + [" ".join(form)]
            + terms[start + 1:])
        if rewritten != original and rewritten not in out:
            out.append(rewritten)
    return tuple(out)


def _validate(query: Any, limit: int, ranking: str,
              candidates: str) -> list[str]:
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an int in 1..100")
    if ranking not in _RANKINGS:
        raise ValueError(
            "ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ("and", "relaxed"):
        raise ValueError(
            "candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError(
            "query must have at most 20 unique terms")
    return terms


def search_brazil_state_uf_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with state/UF rescue.

    Opt-in.  Fires only when the AND set is empty;
    additive and capped at floor(limit*3/10) over a
    relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [
        {**hit, "brazil_state_uf_equivalence": False,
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
                                ranking=ranking,
                                candidates="and"):
            key = (hit["source"], hit["id"])
            if key not in seen:
                seen.add(key)
                rescued.append(
                    {**hit,
                     "brazil_state_uf_equivalence": True,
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
