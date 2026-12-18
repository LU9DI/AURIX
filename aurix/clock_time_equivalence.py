"""Opt-in PT-BR clock-time equivalence rescue.

Gap: ``14h30`` is one token, ``14:30`` splits to ``14 30``,
and ``14 horas e 30 minutos`` / ``2h30 da tarde`` share no
time token with either; any direction can empty the AND
set.  Date/numeric/unit/identifier slices never read a
clock time.  Design, guards and frozen synthetic gate:
docs/CLOCK_TIME_EQUIVALENCE.md.  Opt-in only;
``ContentIndex.search`` and every default byte-identical.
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
_PERIOD = r"(?:\s+(?:da\s+(tarde|noite|manha|madrugada)|(am|pm)\b))?"
_ANCHOR = r"(?:(as|ao)\s+)?"
# meio-dia/meia-noite | Hh[MM[min]] | H horas [e MM minutos]
# | H:MM, each with optional anchor and period phrase.
_UNIT_RE = re.compile(
    r"(?<![\w.,-])(?:"
    + _ANCHOR + r"(meio-dia|meia-noite)\b"
    r"|(as|ao)\s+(meio\s+dia|meia\s+noite)\b"
    r"|" + _ANCHOR + r"(\d{1,2})(?:h|hs)(?:(\d{1,2})(?:min)?)?"
    + _PERIOD
    + r"|" + _ANCHOR + r"(\d{1,2})\s+(horas?)\b"
    r"(?:\s+e\s+(\d{1,2})\s+(?:minutos?|min)\b)?" + _PERIOD
    + r"|" + _ANCHOR + r"(\d{1,2}):(\d{2})" + _PERIOD
    + r")(?![\w:])")
_CONTEXT_REFUSE_RE = re.compile(
    r"\b(placar|capitulo|versiculo)\b")
_DURATION_BEFORE = {"durante", "por", "ha", "faz", "duracao"}


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).lower()


def equivalent_forms(minutes: int) -> tuple[str, ...]:
    """Index-token forms of exactly the same clock time."""
    if type(minutes) is not int or not 0 <= minutes < 24 * 60:
        return ()
    h, m = divmod(minutes, 60)
    forms = {f"{h}h{m:02d}", f"{h:02d}h{m:02d}",
             f"{h} {m:02d}", f"{h:02d} {m:02d}",
             f"{h}h{m:02d}min"}
    hora = "1 hora" if h == 1 else f"{h} horas"
    if m == 0:
        forms |= {f"{h}h", f"{h:02d}h", f"{h} hs", hora}
    else:
        minuto = "1 minuto" if m == 1 else f"{m} minutos"
        forms.add(f"{hora} e {minuto}")
    if h > 12:
        period = "tarde" if h <= 17 else "noite"
        forms.add(f"{h - 12}h{m:02d} da {period}")
        forms.add(f"{h - 12} {m:02d} pm")
    elif h == 12:
        forms.add(f"12h{m:02d} da tarde")
        forms.add(f"12 {m:02d} pm")
        if m == 0:
            forms.add("meio dia")
    elif h == 0:
        forms.add(f"12 {m:02d} am")
        forms.add(f"0h{m:02d} da madrugada")
        if m == 0:
            forms.add("meia noite")
    else:
        forms.add(f"{h}h{m:02d} da manha")
        forms.add(f"{h} {m:02d} am")
        if h <= 5:
            forms.add(f"{h}h{m:02d} da madrugada")
    return tuple(sorted(forms))


def _to_minutes(hour: int, minute: int, period: str | None,
                anchor: bool, spelled: bool) -> int:
    """Exact minutes or ValueError=refuse (ambiguity)."""
    if minute > 59:
        raise ValueError
    if period is not None:
        if hour > 12 or hour == 0:
            raise ValueError  # 13h30 da tarde: not 12h clock
        if period in ("tarde", "pm"):
            hour24 = hour if hour == 12 else hour + 12
        elif period == "noite":
            if hour == 12 or hour <= 4:
                raise ValueError  # 1h da noite is ambiguous
            hour24 = hour + 12
        elif period == "am":
            hour24 = 0 if hour == 12 else hour
        else:  # manha / madrugada
            if hour == 12:
                raise ValueError
            if period == "madrugada" and hour >= 6:
                raise ValueError
            hour24 = hour
    else:
        if hour > 23:
            raise ValueError
        if spelled and hour <= 12 and not anchor:
            raise ValueError  # bare '2 horas': duration?
        hour24 = hour
    return hour24 * 60 + minute


def _parse(query: str) -> tuple[list[str], list] | None:
    """(terms with unit placeholders, units) or None=refuse."""
    folded = _fold(query)
    if _CONTEXT_REFUSE_RE.search(folded):
        return None
    if re.search(r"-\s*\d", folded):
        return None  # negative / range, not a clock time
    if re.search(r"\d{1,2}:\d{2}:\d{2}", folded):
        return None  # seconds form not covered
    placeholders: dict[str, int] = {}

    def unit(match: re.Match) -> str:
        before = _tokens(folded[:match.start()])
        if before and before[-1] in _DURATION_BEFORE:
            raise ValueError
        after = folded[match.end():]
        if re.match(r"\s+de\b", after):
            raise ValueError  # '2 horas de espera': duration
        g = match.groups()
        # groups: 0 anchor,1 meio-dia, 2 anchor,3 meio dia,
        # 4 anchor,5 H,6 MM,7 period,8 ampm,
        # 9 anchor,10 H,11 hora(s),12 MM,13 period,14 ampm,
        # 15 anchor,16 H,17 MM,18 period,19 ampm
        if g[1] is not None or g[3] is not None:
            word = g[1] or g[3]
            minutes = 12 * 60 if "meio" in word else 0
        elif g[5] is not None:
            minutes = _to_minutes(
                int(g[5]), int(g[6]) if g[6] else 0,
                g[7] or g[8], g[4] is not None, spelled=False)
        elif g[10] is not None:
            if g[12] is None and re.match(r"\s+e\s+\d", after):
                raise ValueError  # '14 horas e 30' truncated
            minutes = _to_minutes(
                int(g[10]), int(g[12]) if g[12] else 0,
                g[13] or g[14], g[9] is not None, spelled=True)
        else:
            minutes = _to_minutes(
                int(g[16]), int(g[17]), g[18] or g[19],
                g[15] is not None, spelled=False)
        key = f"clock{len(placeholders)}x"
        placeholders[key] = minutes
        return f" {key} "

    try:
        collapsed = _UNIT_RE.sub(unit, folded)
    except ValueError:
        return None
    if re.search(r"\d:\d", collapsed):
        return None  # leftover malformed time literal
    terms = _tokens(collapsed)
    units = [(i, i + 1, placeholders[t])
             for i, t in enumerate(terms) if t in placeholders]
    return terms, units


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-time rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query)
    if parsed is None:
        return ()
    terms, units = parsed[0], parsed[1][:_MAX_UNITS]
    if not units:
        return ()
    original = " ".join(_tokens(query))
    options = [list(equivalent_forms(v)) for _s, _e, v in units]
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


def search_clock_time_equivalence(index: Any, query: str, *,
                                  limit: int = 10,
                                  ranking: str = "current",
                                  candidates: str = "relaxed"
                                  ) -> list[dict[str, Any]]:
    """Baseline search with clock-time rescue. Opt-in."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "clock_time_equivalence": False,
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
                                "clock_time_equivalence": True,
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
