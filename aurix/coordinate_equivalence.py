"""Opt-in geographic-coordinate equivalence rescue.

Gap: ``coordenadas 23°33'02"S 46°38'00"O`` and
``coordenadas -23.5506 -46.6333`` name the same point (to
the nearest arcsecond) with almost no shared token, so the
AND set empties against a document written the other way.
A pair is parsed only with an explicit context token
(coordenadas/latitude/gps/...): a bare number pair is a
price or a dimension pair, never touched.  Equivalence is
to the nearest-arcsecond cell (declared quantization,
~31 m of latitude), never an exact point identity;
ambiguous or unstable forms are refused, not guessed.
Design, guards and frozen synthetic gate:
docs/COORDINATE_EQUIVALENCE.md.  Default byte-identical.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_RANKINGS = ("current", "idf", "bm25")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({
    "coordenada", "coordenadas", "latitude", "longitude",
    "lat", "long", "gps", "mapa", "localizacao",
    "geografica", "geograficas", "geo"})
_LAT_HEMI = r"(?:norte|sul|n|s)"
_LON_HEMI = r"(?:oeste|leste|o|l|w|e)"
_SEP = r"[\s,;]+"
_DMS_AXIS = (
    r"(?P<{p}d>\d{{1,3}})\s*(?:°|graus)\s*"
    r"(?P<{p}m>\d{{1,2}})\s*(?:'|minutos)\s*"
    r"(?P<{p}s>\d{{1,2}})\s*(?:\"|segundos)?\s*"
    r"(?P<{p}h>{hemi})\b")
_DMS_RE = re.compile(
    r"(?<![\w.,+\-])"
    + _DMS_AXIS.format(p="a", hemi=_LAT_HEMI)
    + _SEP
    + _DMS_AXIS.format(p="b", hemi=_LON_HEMI)
    + r"(?![\w.,])")
_DEC_AXIS = (
    r"(?P<{p}sign>[+\-])?(?P<{p}i>\d{{1,3}})"
    r"[.,](?P<{p}f>\d{{4,6}})"
    r"(?:\s*(?P<{p}h>{hemi})\b)?")
_DEC_RE = re.compile(
    r"(?<![\w.,+\-])"
    + _DEC_AXIS.format(p="a", hemi=_LAT_HEMI)
    + _SEP
    + _DEC_AXIS.format(p="b", hemi=_LON_HEMI)
    + r"(?![\w.,])")
_NEGATIVE = {"sul", "s", "oeste", "o", "w"}
_BOUNDARY_EPS = 0.05  # arcseconds from the half-second edge


def _fold(text: str) -> str:
    text = text.replace("º", "°").replace("′", "'")
    text = text.replace("″", '"')
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def _dms_arcsec(match: re.Match, p: str,
                limit: int) -> int | None:
    deg = int(match.group(p + "d"))
    minutes = int(match.group(p + "m"))
    seconds = int(match.group(p + "s"))
    if deg > limit or minutes > 59 or seconds > 59:
        return None
    if deg == limit and (minutes or seconds):
        return None  # pole/antimeridian must be exact
    total = deg * 3600 + minutes * 60 + seconds
    if match.group(p + "h") in _NEGATIVE:
        total = -total
    return total


def _dec_arcsec(match: re.Match, p: str,
                limit: int) -> int | None:
    int_part = match.group(p + "i")
    if len(int_part) > 1 and int_part.startswith("0"):
        return None  # leading zero: a code, not a coordinate
    value = float(f"{int_part}.{match.group(p + 'f')}")
    if value > limit:
        return None
    sign, hemi = match.group(p + "sign"), match.group(p + "h")
    if sign is None and hemi is None:
        return None  # bare positive: price/dimension pair
    negative = sign == "-" or hemi in _NEGATIVE
    if sign is not None and hemi is not None:
        if (sign == "-") != (hemi in _NEGATIVE):
            return None  # sign and hemisphere disagree
    arcsec = value * 3600.0
    frac = arcsec - int(arcsec)
    if abs(frac - 0.5) < _BOUNDARY_EPS:
        return None  # nearest-arcsecond cell unstable
    total = round(arcsec)
    return -total if negative else total


def _parse(query: str, *, require_context: bool
           ) -> tuple[list[str], int, int] | None:
    """(terms with pair placeholder, lat", lon") or None."""
    folded = _fold(query)
    if require_context and not _CONTEXT.intersection(
            _tokens(folded)):
        return None  # no context: never touched
    for pattern, convert in ((_DMS_RE, _dms_arcsec),
                             (_DEC_RE, _dec_arcsec)):
        matches = list(pattern.finditer(folded))
        if not matches:
            continue
        if len(matches) > 1:
            return None  # one pair per query
        match = matches[0]
        lat = convert(match, "a", 90)
        lon = convert(match, "b", 180)
        if lat is None or lon is None or (lat == 0 and lon == 0):
            return None
        collapsed = (folded[:match.start()] + " zx0zx "
                     + folded[match.end():])
        terms = _tokens(collapsed)
        if any(any(c.isdigit() for c in t) for t in terms
               if t != "zx0zx"):
            return None  # leftover number: refuse outright
        return terms, lat, lon
    return None


def _axis_forms(arcsec: int, axis: str) -> dict[str, str]:
    total = abs(arcsec)
    deg, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    if axis == "lat":
        word = "sul" if arcsec < 0 else "norte"
        letter = alt = "s" if arcsec < 0 else "n"
    else:
        word = "oeste" if arcsec < 0 else "leste"
        letter = "o" if arcsec < 0 else "l"
        alt = "w" if arcsec < 0 else "e"
    # Minutes/seconds zero-padded: the usual written DMS
    # form (23°33'02"S) tokenizes that way.
    forms = {
        "dms_word": f"{deg} {minutes:02d} {seconds:02d} {word}",
        "dms_letter": f"{deg} {minutes:02d} {seconds:02d} {letter}",
        "dms_letter_alt": f"{deg} {minutes:02d} {seconds:02d} {alt}",
    }
    for places in (4, 6):
        int_part, frac = f"{total / 3600:.{places}f}".split(".")
        forms[f"dec{places}_bare"] = f"{int_part} {frac}"
        forms[f"dec{places}_word"] = f"{int_part} {frac} {word}"
    return forms


_FORM_ORDER = ("dms_word", "dms_letter", "dms_letter_alt",
               "dec4_word", "dec4_bare", "dec6_word",
               "dec6_bare")


def _forms(lat: int, lon: int) -> tuple[str, ...]:
    lat_forms, lon_forms = (_axis_forms(lat, "lat"),
                            _axis_forms(lon, "lon"))
    out = [f"{lat_forms[k]} {lon_forms[k]}"
           for k in _FORM_ORDER]
    return tuple(dict.fromkeys(out))


def equivalent_forms(pair: str) -> tuple[str, ...]:
    """Index-token forms of the same coordinate pair.

    A bare pair without context is accepted here (the
    caller asserts it is a coordinate pair); query parsing
    in ``transformed_queries`` enforces the context guard.
    """
    if not isinstance(pair, str):
        return ()
    parsed = _parse(pair, require_context=False)
    if parsed is None:
        return ()
    terms, lat, lon = parsed
    if terms != ["zx0zx"]:
        return ()
    return _forms(lat, lon)


def transformed_queries(query: str) -> tuple[str, ...]:
    """Equivalent-coordinate rewrites, original excluded."""
    if not isinstance(query, str):
        return ()
    parsed = _parse(query, require_context=True)
    if parsed is None:
        return ()
    terms, lat, lon = parsed
    start = terms.index("zx0zx")
    original = " ".join(_tokens(query))
    out: list[str] = []
    for form in _forms(lat, lon):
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


def search_coordinate_equivalence(
        index: Any, query: str, *, limit: int = 10,
        ranking: str = "current",
        candidates: str = "relaxed") -> list[dict[str, Any]]:
    """Baseline search with coordinate rescue. Opt-in.

    Fires only when the AND set is empty; additive and
    capped at floor(limit*3/10) over a relaxed baseline.
    """
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit,
                            ranking=ranking,
                            candidates=candidates)
    untouched = [{**hit, "coordinate_equivalence": False,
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
                    {**hit, "coordinate_equivalence": True,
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
