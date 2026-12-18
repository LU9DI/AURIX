"""Opt-in PT-BR hair-color shade-code rescue.

Gap: ``tintura 7.0`` and ``tintura loiro medio`` name
the same universal shade height by code vs name, with
disjoint tokens, so AND empties across notations.
Hair context mandatory outside span; bare/off-table/
two-form/guard-sense queries refused, never snapped.
Closed declared table, 9 rows (see
docs/HAIR_COLOR_EQUIVALENCE.md, sha256
06d86aa5547a4d2c08fe6b44480a9d29484132ef3435461a76692009f2769c03).
Ambiguous 2.0 deliberately excluded. Default
byte-identical; nothing wired into ContentIndex.search.
"""
from __future__ import annotations
import re
import unicodedata
_RANKINGS = ('current', 'idf', 'bm25')
_TOKEN_RE = re.compile('[^\\W_]+', re.UNICODE)
_MAX_TERMS = 20
_CONTEXT = frozenset({'tintura', 'coloracao', 'tonalizante', 'cabelo', 'cabelos', 'capilar', 'mechas', 'luzes', 'salao', 'cabeleireiro', 'colorista', 'nuance', 'colorir', 'tingir', 'permanente', 'descoloracao', 'matizador', 'banho', 'brilho'})
_GUARD = frozenset({'barba', 'bigode', 'sobrancelha', 'cilios', 'henna', 'descolorante', 'oxigenada', 'peruca', 'aplique', 'extensao', 'maquiagem', 'batom', 'esmalte', 'base', 'corretivo', 'parede', 'acrilica', 'latex', 'automotiva', 'carro', 'moto', 'tecido', 'couro', 'sapato', 'bolsa', 'acinzentado', 'acinzentada', 'dourado', 'dourada', 'cobre', 'acobreado', 'acobreada', 'vermelho', 'vermelha', 'mogno', 'chocolate', 'mel', 'caramelo', 'azulado', 'azulada', 'violeta', 'perolado', 'perolada', 'irisado', 'irisada', 'mate'})
_ROWS = ((('1', '0'), ('preto',)), (('3', '0'), ('castanho', 'escuro')), (('4', '0'), ('castanho', 'medio')), (('5', '0'), ('castanho', 'claro')), (('6', '0'), ('loiro', 'escuro'), ('louro', 'escuro')), (('7', '0'), ('loiro', 'medio'), ('louro', 'medio')), (('8', '0'), ('loiro', 'claro'), ('louro', 'claro')), (('9', '0'), ('loiro', 'muito', 'claro'), ('louro', 'muito', 'claro')), (('10', '0'), ('loiro', 'clarissimo'), ('louro', 'clarissimo')))

def _fold(t):
    return ''.join((c for c in unicodedata.normalize('NFKD', t) if not unicodedata.combining(c))).lower()

def _tokens(t):
    return _TOKEN_RE.findall(_fold(t))

def _spans(tokens):
    hits = []
    for row in _ROWS:
        for form in row:
            n = len(form)
            for i in range(len(tokens) - n + 1):
                if tuple(tokens[i:i + n]) == form:
                    hits.append((i, i + n, row))
    hits.sort(key=lambda h: (-(h[1] - h[0]), -sum((len(t) for t in tokens[h[0]:h[1]])), h[0]))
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
    """Index-token forms of same shade row; off-table -> ()."""
    if not isinstance(unit, str):
        return ()
    p = _parse(unit, require_context=False)
    return () if p is None else tuple((' '.join(f) for f in p[1]))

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
    for form in row:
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

def search_hair_color_equivalence(index, query, *, limit=10, ranking='current', candidates='relaxed'):
    """Baseline search with hair-color rescue.
    Opt-in; fires only when AND empty; additive,
    capped floor(limit*3/10) over a relaxed baseline."""
    terms = _validate(query, limit, ranking, candidates)
    if not terms:
        return []
    baseline = index.search(query, limit=limit, ranking=ranking, candidates=candidates)
    untouched = [{**h, 'hair_color_equivalence': False, 'transformed_query': None} for h in baseline]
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
                rescued.append({**hit, 'hair_color_equivalence': True, 'transformed_query': rewritten})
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
