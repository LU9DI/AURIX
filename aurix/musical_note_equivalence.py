"""Opt-in musical-note (pitch) equivalence rescue.

Gap: ``nota la4``, ``nota a4``, ``nota 440 hz`` and
``nota midi 69`` name the same pitch with no shared token,
so the AND set empties against a document written another
way.  A pitch is parsed only with an explicit music
context token; paper/school/fiscal contexts are refused.
Closed exact table: natural notes, octaves 3..5, A440
equal temperament; accidentals and off-table values are
refused, never snapped.  Design, guards and frozen
synthetic gate: docs/MUSICAL_NOTE_EQUIVALENCE.md.  Default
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
    "nota", "notas", "musical", "musica",
    "afinacao", "diapasao", "frequencia"})
_GUARD_WORDS = frozenset({
    "papel", "folha", "impressora", "prova", "escola",
    "aluno", "fiscal", "sustenido", "bemol"})
# (solfejo, letter, semitone offset from C)
_NATURALS = (
    ("do", "c", 0), ("re", "d", 2), ("mi", "e", 4),
    ("fa", "f", 5), ("sol", "g", 7), ("la", "a", 9),
    ("si", "b", 11))


def _freq(midi: int) -> str:
    value = 440.0 * 2 ** ((midi - 69) / 12)
    text = f"{value:.2f}"
    if text.endswith(".00"):
        text = text[:-3]
    return text.replace(".", ",")


# midi -> (solfejo+octave, letter+octave, freq PT-BR)
_TABLE = {}
for _octave in (3, 4, 5):
    for _sol, _letter, _semi in _NATURALS:
        _midi = 12 * (_octave + 1) + _semi
        _TABLE[_midi] = (f"{_sol}{_octave}",
                         f"{_letter}{_octave}",
                         _freq(_midi))


def _forms(midi: int) -> tuple[str, ...]:
    solfejo, letter, freq = _TABLE[midi]
    return (solfejo, letter, f"{freq} hz",
            f"{freq} hertz", f"midi {midi}")


_FORMS = {m: _forms(m) for m in _TABLE}
_BY_FORM = {form: m for m, forms in _FORMS.items()
            for form in forms}
# Dot-decimal / ,00 spellings: parse-only, never generated.
for _m, (_s, _l, _f) in _TABLE.items():
    if "," in _f:
        _BY_FORM[f"{_f.replace(',', '.')} hz"] = _m
        _BY_FORM[f"{_f.replace(',', '.')} hertz"] = _m
    else:
        _BY_FORM[f"{_f},00 hz"] = _m
        _BY_FORM[f"{_f},00 hertz"] = _m
_LABEL_RE = re.compile(
    r"(?<![\w.,+\-#])("
    + "|".join(
        re.escape(form).replace(r"\ ", r"\s+")
        for form in sorted(_BY_FORM, key=len, reverse=True))
    + r")(?![\w.,#])")


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int] | None:
    """(terms with pitch placeholder, canonical MIDI)."""
    folded = _fold(query)
    tokens = _tokens(folded)
    if require_context:
        if not _CONTEXT.intersection(tokens):
            return None  # no context: never touched
        if _GUARD_WORDS.intersection(tokens):
            return None  # paper/school/fiscal/accidental
    found = [(match.start(), match.end(),
              _BY_FORM[" ".join(match.group(1).split())])
             for match in _LABEL_RE.finditer(folded)]
    if len(found) != 1:
        return None  # exactly one pitch unit per query
    start, end, midi = found[0]
    collapsed = folded[:start] + " zx0zx " + folded[end:]
    terms = _tokens(collapsed)
    if any(any(c.isdigit() for c in t) for t in terms
           if t != "zx0zx"):
        return None  # leftover number: refuse outright
    return terms, midi


def equivalent_forms(pitch: str) -> tuple[str, ...]:
    """Index-token forms of the same pitch.

    A bare pitch without context is accepted here (the
    caller asserts it is a musical note); query parsing in
    ``transformed_queries`` enforces the context guard.
    """
    if not isinstance(pitch, str):
        return ()
    parsed = _parse(pitch, require_context=False)
    if parsed is None:
        return ()
    terms, canonical = parsed
    if terms != ["zx0zx"]:
        return ()
    return _FORMS[canonical]


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent musical-note rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, midi = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _FORMS[midi]:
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


def search_musical_note_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with musical-note rescue. Opt-in.

    Fires only when the AND set is empty; additive and
    capped at floor(limit*3/10) over a relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "musical_note_equivalence": False,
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
                    {**hit, "musical_note_equivalence": True,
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
