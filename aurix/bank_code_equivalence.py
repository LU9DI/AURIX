"""Opt-in PT-BR bank code/name rescue.

Gap: ``banco 341`` / ``codigo 237`` (Febraban
compensation code) and ``banco itau`` /
``banco bradesco`` name the same institution with no
shared token, so the AND set empties against a text
written the other way. A banking context token outside
the matched span is mandatory; bare codes/names,
undeclared codes, short/long code spellings (leading
zeros are part of the code), account/stock/amount/
harvest senses and other code systems are refused,
never snapped. Closed declared table (12 rows).
Design, guards and frozen synthetic gate:
docs/BANK_CODE_EQUIVALENCE.md. Default
byte-identical; nothing wired into ContentIndex.search.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20

# Closed declared table: exact 3-digit Febraban code ->
# name forms (primary first). Subset by design.
_TABLE: tuple[tuple[str, tuple[tuple[str, ...], ...]], ...] = (
    ("001", (("banco", "do", "brasil"),)),
    ("033", (("santander",), ("santander", "brasil"))),
    ("077", (("inter",), ("banco", "inter"))),
    ("104", (("caixa", "economica"),
             ("caixa", "economica", "federal"))),
    ("136", (("unicred",),)),
    ("237", (("bradesco",),)),
    ("260", (("nubank",), ("nu", "pagamentos"))),
    ("341", (("itau",), ("itau", "unibanco"))),
    ("422", (("safra",),)),
    ("655", (("bv",), ("votorantim",))),
    ("748", (("sicredi",),)),
    ("756", (("sicoob",),)),
)
_CONTEXT = frozenset({
    "banco", "codigo", "febraban", "transferencia",
    "ted"})
# Other senses/systems: refuse when present OUTSIDE
# the matched span.
_GUARD_WORDS = frozenset({
    "agencia", "conta", "digito", "cartao", "fatura",
    "boleto", "emprestimo", "financiamento", "acao",
    "acoes", "bolsa", "dividendo", "preco", "reais",
    "valor", "cpf", "cnpj", "cep", "barras",
    "rastreio", "ddd", "operadora", "produto", "erro",
    "area", "central", "soja", "milho", "colheita",
    "agricola"})


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _forms(row: int) -> tuple[tuple[str, ...], ...]:
    """Index-token forms of one table row."""
    code, names = _TABLE[row]
    return ((code,),) + names


def _spans(tokens: list[str]):
    """(start, end, row) institution-expression hits.

    Shapes: exact declared 3-digit code token, or a
    declared name token sequence. Undeclared codes and
    short/long spellings yield no hit, never snapped.
    """
    hits = []
    for row in range(len(_TABLE)):
        for form in _forms(row):
            size = len(form)
            for i in range(len(tokens) - size + 1):
                if tuple(tokens[i:i + size]) == form:
                    hits.append((i, i + size, row))
    hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    kept = []
    for hit in hits:
        if any(hit[0] < k[1] and k[0] < hit[1]
               for k in kept):
            continue
        kept.append(hit)
    return sorted(kept)


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int, tuple] | None:
    """(terms w/ placeholder span, row, matched)."""
    tokens = _tokens(query)
    hits = _spans(tokens)
    if len(hits) != 1:
        return None  # exactly one institution per query
    start, end, row = hits[0]
    leftover = tokens[:start] + tokens[end:]
    if require_context and not _CONTEXT.intersection(
            leftover):
        return None  # no banking context: untouched
    if _GUARD_WORDS.intersection(leftover):
        return None  # other sense/system: refuse
    if any(any(c.isdigit() for c in t) for t in leftover):
        return None  # leftover number: refuse
    if not require_context and (start, end) != (0, len(tokens)):
        return None  # bare expression only
    terms = tokens[:start] + ["zx0zx"] + tokens[end:]
    return terms, row, tuple(tokens[start:end])


def equivalent_forms(unit: str) -> tuple[str, ...]:
    """Index-token forms of the same institution.

    A bare expression without context is accepted here
    (the caller asserts it is a bank code/name);
    parsing in ``transformed_queries`` enforces
    context/guards. Undeclared codes return ``()``.
    """
    if not isinstance(unit, str):
        return ()
    parsed = _parse(unit, require_context=False)
    if parsed is None:
        return ()
    return tuple(" ".join(f) for f in _forms(parsed[1]))


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent code/name rewrites, excl. original."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, row, matched = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _forms(row):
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


def search_bank_code_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with bank code/name rescue.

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
        {**hit, "bank_code_equivalence": False,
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
                     "bank_code_equivalence": True,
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
