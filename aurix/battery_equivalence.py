"""Opt-in battery-size equivalence rescue.

Gap: ``pilha palito`` and ``pilha AAA`` / ``pilha LR03``
name the same cell with no shared size token, so the AND
set empties against a document written the other way.  A
size is parsed only with an explicit context token
(pilha/bateria): bare ``palito`` is a toothpick, bare
``grande`` is a generic adjective.  Closed exact table
(7 sizes: AAA/AA/C/D/9V/CR2032/LR44 across PT-BR
colloquial, ANSI and IEC naming); off-table sizes are
refused, never snapped.  Design, guards and frozen
synthetic gate: docs/BATTERY_EQUIVALENCE.md.  Default
byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({
    "pilha", "pilhas", "bateria", "baterias"})
_GUARD_WORDS = frozenset({
    "carro", "automotiva", "automotivo", "veiculo",
    "caminhao", "moto", "celular", "notebook", "solar",
    "estacionaria", "tracionaria", "dente", "fosforo",
    "churrasco", "espeto"})
# canonical size -> generated rewrite forms (index tokens).
_FORMS = {
    "aaa": ("aaa", "palito", "lr03", "r03"),
    "aa": ("aa", "pequena", "lr6", "r6"),
    "c": ("c", "media", "lr14", "r14"),
    "d": ("d", "grande", "lr20", "r20"),
    "9v": ("9v", "9 volts", "6lr61", "6f22", "pp3",
           "mn1604"),
    "cr2032": ("cr2032", "dl2032", "ecr2032"),
    "lr44": ("lr44", "ag13", "a76", "sr44"),
}
# Parse-only aliases (accepted, never generated).
_PARSE_ALIASES = {"9 volt": "9v"}
_BY_FORM = {form: size for size, forms in _FORMS.items()
            for form in forms}
_BY_FORM.update(_PARSE_ALIASES)
_LABEL_RE = re.compile(
    r"(?<![\w.,+\-])("
    + "|".join(
        re.escape(form).replace(r"\ ", r"\s+")
        for form in sorted(_BY_FORM, key=len, reverse=True))
    + r")(?![\w.,])")


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], str] | None:
    """(terms with size placeholder, canonical size)."""
    folded = _fold(query)
    tokens = _tokens(folded)
    if require_context:
        if not _CONTEXT.intersection(tokens):
            return None  # no context: never touched
        if _GUARD_WORDS.intersection(tokens):
            return None  # car/phone/toothpick context
    found = [(match.start(), match.end(),
              _BY_FORM[" ".join(match.group(1).split())])
             for match in _LABEL_RE.finditer(folded)]
    if len(found) != 1:
        return None  # exactly one size unit per query
    start, end, size = found[0]
    collapsed = folded[:start] + " zx0zx " + folded[end:]
    terms = _tokens(collapsed)
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, size


def equivalent_forms(size: str) -> tuple[str, ...]:
    """Index-token forms of the same battery size.

    A bare size without context is accepted here (the
    caller asserts it is a battery size); query parsing in
    ``transformed_queries`` enforces the context guard.
    """
    if not isinstance(size, str):
        return ()
    parsed = _parse(size, require_context=False)
    if parsed is None:
        return ()
    terms, canonical = parsed
    if terms != ["zx0zx"]:
        return ()
    return _FORMS[canonical]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent battery-size rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, size = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[size]:
        rewritten = " ".join(
            terms[:start] + [form] + terms[start + 1:])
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


def search_battery_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with battery-size rescue. Opt-in.

    Fires only when the AND set is empty; additive and
    capped at floor(limit*3/10) over a relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "battery_equivalence": False,
                  "transformed_query": None}
                 for hit in baseline]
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
                    {**hit, "battery_equivalence": True,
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
