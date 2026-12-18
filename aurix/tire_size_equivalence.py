"""Opt-in PT-BR passenger tire size rescue.

Gap: ``pneu 175/65 R14``, ``pneu 175/65R14``,
``pneu 175/65-14``, ``pneu 175/65 aro 14`` name the same
size with different tokens, so AND empties across
notations. Pneu context mandatory; bare/off-range/
off-step/decimal/two-size/guard-sense queries refused,
never snapped. Declared ranges: width 135-335 step 5,
profile 25-85 step 5, rim 12-24. Design and frozen
gate: docs/TIRE_SIZE_EQUIVALENCE.md. Default
byte-identical; nothing wired into ContentIndex.search.
"""
from __future__ import annotations
import re
import unicodedata
_RANKINGS = ('current', 'idf', 'bm25')
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({'pneu', 'pneus'})
_GUARD = frozenset({'moto', 'motocicleta', 'bicicleta', 'bike', 'caminhao', 'onibus', 'trator', 'agricola', 'calibragem', 'pressao', 'psi', 'kpa'})

def _fold(t):
    return ''.join((c for c in unicodedata.normalize('NFKD', t) if not unicodedata.combining(c))).lower()

def _tokens(t):
    return _TOKEN_RE.findall(_fold(t))

def _valid(w, p, r):
    return 135 <= w <= 335 and w % 5 == 0 and (25 <= p <= 85) and (p % 5 == 0) and (12 <= r <= 24)

def _forms(size):
    w, p, r = (str(x) for x in size)
    return ((w, p, f'r{r}'), (w, f'{p}r{r}'), (w, p, r), (w, p, 'aro', r), (w, p, 'r', r), (f'{w}{p}r{r}',))

def _spans(tokens):
    hits = []
    n = len(tokens)

    def num(t):
        return int(t) if t.isdigit() else None
    for i in range(n):
        t = tokens[i]
        m = re.fullmatch('(\\d{3})(\\d{2})r(\\d{2})', t)
        if m:
            s = tuple((int(x) for x in m.groups()))
            if _valid(*s):
                hits.append((i, i + 1, s))
        w = num(t)
        if w is None or i + 1 >= n:
            continue
        m = re.fullmatch('(\\d{2})r(\\d{2})', tokens[i + 1])
        if m:
            s = (w, int(m.group(1)), int(m.group(2)))
            if _valid(*s):
                hits.append((i, i + 2, s))
            continue
        p = num(tokens[i + 1])
        if p is None or i + 2 >= n:
            continue
        m = re.fullmatch('r(\\d{2})', tokens[i + 2])
        if m:
            s = (w, p, int(m.group(1)))
            if _valid(*s):
                hits.append((i, i + 3, s))
        r = num(tokens[i + 2])
        if r is not None and _valid(w, p, r):
            hits.append((i, i + 3, (w, p, r)))
        if i + 3 < n and tokens[i + 2] in ('aro', 'r'):
            r = num(tokens[i + 3])
            if r is not None and _valid(w, p, r):
                hits.append((i, i + 4, (w, p, r)))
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
    start, end, size = hits[0]
    leftover = tokens[:start] + tokens[end:]
    if require_context and (not _CONTEXT.intersection(leftover)):
        return None
    if _GUARD.intersection(leftover):
        return None
    if any((any((c.isdigit() for c in t)) for t in leftover)):
        return None
    if not require_context and (start, end) != (0, len(tokens)):
        return None
    return (tokens[:start] + ['zx0zx'] + tokens[end:], size, tuple(tokens[start:end]))

def equivalent_forms(unit):
    """Index-token forms of the same size; off-range -> ()."""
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
    terms, size, matched = p
    start = terms.index('zx0zx')
    original = ' '.join(_tokens(query))
    out = []
    for form in _forms(size):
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

def search_tire_size_equivalence(index, query, *, limit=10, ranking='current', candidates='relaxed'):
    """Baseline search with tire size rescue. Opt-in;
    fires only when AND empty; additive, capped
    floor(limit*3/10) over a relaxed baseline."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking, candidates=candidates)
    untouched = [{**h, 'tire_size_equivalence': False, 'transformed_query': None} for h in baseline]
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
                rescued.append({**hit, 'tire_size_equivalence': True, 'transformed_query': rewritten})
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
