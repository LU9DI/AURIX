"""Opt-in PT-BR gold fineness (karat <-> per mille) rescue.

Gap: ``ouro 18k``, ``ouro 18 quilates``, ``ouro 750``,
``ouro 750 milesimos`` name the same purity with
different tokens, so AND empties across notations.
Ouro context mandatory; bare/off-table/fractional/
two-purity/guard-sense queries refused, never snapped.
Closed declared table 10k<->417, 14k<->585, 18k<->750,
22k<->916, 24k<->999. Design and frozen gate:
docs/GOLD_FINENESS_EQUIVALENCE.md. Default
byte-identical; nothing wired into ContentIndex.search.
"""
from __future__ import annotations
import re
import unicodedata
_RANKINGS = ('current', 'idf', 'bm25')
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({'ouro'})
_GUARD = frozenset({'folheado', 'folheada', 'banhado', 'banhada', 'chapado', 'bijuteria', 'semijoia', 'prata', 'platina', 'diamante', 'pedra', 'gema', 'ct', 'carat', 'meio', 'meia'})
_TABLE = ((10, 417), (14, 585), (18, 750), (22, 916), (24, 999))
_BY_K = {k: f for k, f in _TABLE}
_BY_F = {f: k for k, f in _TABLE}

def _fold(t):
    return ''.join((c for c in unicodedata.normalize('NFKD', t) if not unicodedata.combining(c))).lower()

def _tokens(t):
    return _TOKEN_RE.findall(_fold(t))

def _forms(row):
    k, f = row
    return ((f'{k}k',), (str(k), 'k'), (str(k), 'kt'), (str(k), 'quilate'), (str(k), 'quilates'), (str(f),), (str(f), 'milesimos'))

def _spans(tokens):
    hits = []
    n = len(tokens)
    for i, t in enumerate(tokens):
        m = re.fullmatch('(\\d{1,2})k', t)
        if m and int(m.group(1)) in _BY_K:
            k = int(m.group(1))
            hits.append((i, i + 1, (k, _BY_K[k])))
        if t.isdigit() and i + 1 < n and (tokens[i + 1] in ('k', 'kt', 'quilate', 'quilates')):
            k = int(t)
            if k in _BY_K:
                hits.append((i, i + 2, (k, _BY_K[k])))
        if t.isdigit() and int(t) in _BY_F:
            f = int(t)
            row = (_BY_F[f], f)
            if i + 1 < n and tokens[i + 1] == 'milesimos':
                hits.append((i, i + 2, row))
            else:
                hits.append((i, i + 1, row))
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
    """Index-token forms of the same purity; off-table -> ()."""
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

def search_gold_fineness_equivalence(index, query, *, limit=10, ranking='current', candidates='relaxed'):
    """Baseline search with gold fineness rescue. Opt-in;
    fires only when AND empty; additive, capped
    floor(limit*3/10) over a relaxed baseline."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking, candidates=candidates)
    untouched = [{**h, 'gold_fineness_equivalence': False, 'transformed_query': None} for h in baseline]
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
                rescued.append({**hit, 'gold_fineness_equivalence': True, 'transformed_query': rewritten})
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
