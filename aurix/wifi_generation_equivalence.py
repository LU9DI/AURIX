"""Opt-in PT-BR Wi-Fi generation (name <-> IEEE) rescue.

Gap: ``roteador wifi 6``, ``roteador wi-fi 6``,
``roteador 802.11ax`` name the same generation with
different tokens, so AND empties across notations.
Context (roteador/rede/internet/modem) mandatory
outside span; bare/off-table/6E/two-generation/
guard-sense queries refused, never snapped. Closed
declared table 4<->802.11n, 5<->802.11ac,
6<->802.11ax, 7<->802.11be. Design and frozen gate:
docs/WIFI_GENERATION_EQUIVALENCE.md (sha256
b9a25570c0403daf2e22b1a78d2ce500c93123a0c22ad4032a21321a08923ac4).
Default byte-identical; nothing wired into
ContentIndex.search.
"""
from __future__ import annotations
import re
import unicodedata
_RANKINGS = ('current', 'idf', 'bm25')
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({'roteador', 'rede', 'internet', 'modem'})
_GUARD = frozenset({'bluetooth', 'ethernet', 'cabo', 'celular', 'chip', 'movel', 'ghz', 'mhz', 'mbps', 'gbps', 'velocidade', 'download', 'upload', 'plano'})
_TABLE = ((4, '11n'), (5, '11ac'), (6, '11ax'), (7, '11be'))
_BY_GEN = {g: s for g, s in _TABLE}
_BY_STD = {s: g for g, s in _TABLE}

def _fold(t):
    return ''.join((c for c in unicodedata.normalize('NFKD', t) if not unicodedata.combining(c))).lower()

def _tokens(t):
    return _TOKEN_RE.findall(_fold(t))

def _forms(row):
    g, s = row
    return (('wifi', str(g)), ('wi', 'fi', str(g)), ('802', s), ('ieee', '802', s))

def _spans(tokens):
    hits = []
    n = len(tokens)
    for i, t in enumerate(tokens):
        if t == 'wifi' and i + 1 < n and tokens[i + 1].isdigit():
            g = int(tokens[i + 1])
            if g in _BY_GEN:
                hits.append((i, i + 2, (g, _BY_GEN[g])))
        if t == 'wi' and i + 2 < n and (tokens[i + 1] == 'fi') and tokens[i + 2].isdigit():
            g = int(tokens[i + 2])
            if g in _BY_GEN:
                hits.append((i, i + 3, (g, _BY_GEN[g])))
        if t == '802' and i + 1 < n and (tokens[i + 1] in _BY_STD):
            s = tokens[i + 1]
            hits.append((i, i + 2, (_BY_STD[s], s)))
        if t == 'ieee' and i + 2 < n and (tokens[i + 1] == '802') and (tokens[i + 2] in _BY_STD):
            s = tokens[i + 2]
            hits.append((i, i + 3, (_BY_STD[s], s)))
    hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
    kept = []
    for h in hits:
        if any((h[0] < k[1] and k[0] < h[1] for k in kept)):
            continue
        kept.append(h)
    return sorted(kept)

def _parse(query, *, require_context):
    tokens = _tokens(query)
    hits = _spans(tokens)
    if len(hits) != 1:
        return None
    start, end, row = hits[0]
    leftover = tokens[:start] + tokens[end:]
    if require_context and (not _CONTEXT.intersection(leftover)):
        return None
    if _GUARD.intersection(leftover):
        return None
    if any((any((c.isdigit() for c in t)) for t in leftover)):
        return None
    if not require_context and (start, end) != (0, len(tokens)):
        return None
    return (tokens[:start] + ['zx0zx'] + tokens[end:], row, tuple(tokens[start:end]))

def equivalent_forms(unit):
    """Index-token forms of the same generation; off-table -> ()."""
    if not isinstance(unit, str):
        return ()
    p = _parse(unit, require_context=False)
    return () if p is None else tuple((' '.join(f) for f in _forms(p[1])))

def transformed_queries(query):
    if not isinstance(query, str):
        return ()
    p = _parse(query, require_context=True)
    if p is None:
        return ()
    terms, row, matched = p
    start = terms.index('zx0zx')
    original = ' '.join(_tokens(query))
    out = []
    for form in _forms(row):
        if form == matched:
            continue
        r = ' '.join(terms[:start] + [' '.join(form)] + terms[start + 1:])
        if r != original and r not in out:
            out.append(r)
    return tuple(out)

def _validate(query, limit, ranking, candidates):
    if not isinstance(query, str):
        raise ValueError('query must be text')
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('limit must be an int in 1..100')
    if ranking not in _RANKINGS:
        raise ValueError("ranking must be 'current', 'idf' or 'bm25'")
    if candidates not in ('and', 'relaxed'):
        raise ValueError("candidates must be 'and' or 'relaxed'")
    terms = list(dict.fromkeys(_tokens(query)))
    if len(terms) > _MAX_TERMS:
        raise ValueError('query must have at most 20 unique terms')
    return terms

def search_wifi_generation_equivalence(index, query, *, limit=10, ranking='current', candidates='relaxed'):
    """Baseline search with Wi-Fi generation rescue.
    Opt-in; fires only when AND empty; additive,
    capped floor(limit*3/10) over a relaxed baseline."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking, candidates=candidates)
    untouched = [{**h, 'wifi_generation_equivalence': False, 'transformed_query': None} for h in baseline]
    if candidates == 'relaxed':
        if index.search(query, limit=1, ranking=ranking, candidates='and'):
            return untouched
    elif baseline:
        return untouched
    rescued = []
    seen = set()
    for rewritten in transformed_queries(query):
        if index.vocabulary_report(rewritten)['oov_terms']:
            continue
        for hit in index.search(rewritten, limit=100, ranking=ranking, candidates='and'):
            key = (hit['source'], hit['id'])
            if key not in seen:
                seen.add(key)
                rescued.append({**hit, 'wifi_generation_equivalence': True, 'transformed_query': rewritten})
    if not rescued:
        return untouched
    if not baseline:
        return rescued[:limit]
    budget = limit * 3 // 10
    if budget == 0:
        return untouched
    base_keys = {(h['source'], h['id']) for h in baseline}
    fresh = [h for h in rescued if (h['source'], h['id']) not in base_keys]
    if not fresh:
        return untouched
    out = []
    bi = iter(untouched)
    fi = iter(fresh[:budget])
    while len(out) < limit:
        progressed = False
        for _ in range(2):
            h = next(bi, None)
            if h is not None and len(out) < limit:
                out.append(h)
                progressed = True
        h = next(fi, None)
        if h is not None and len(out) < limit:
            out.append(h)
            progressed = True
        if not progressed:
            break
    return out
