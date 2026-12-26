#!/usr/bin/env python3
"""Selecao SO em calibracao dev (PREREG.md): w(bucket), lambda, variante B/C/D
por CV 5-fold agrupada por query. Congela modelo se passar; nao toca o test."""
import hashlib, itertools, json, math, time
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from features import TextStore, extract, metrics, rank_by_scores, rrf, FEATURE_NAMES

OUT = Path.home() / "workspace/aurix-ataque-fracos"
W_GRID = [0.0, 0.1, 0.25, 0.5, 0.75, 1.0]
LAMBDAS = [0.1, 1.0, 10.0]
BUCKETS = ['short', 'medium', 'long']

def load_calib():
    rows = [json.loads(l) for l in open(OUT / 'calib-candidates.jsonl')]
    cache = OUT / 'calib-features.json'
    if cache.exists():
        data = json.loads(cache.read_text())
        if len(data) == len(rows):
            return rows, data
    store = TextStore()
    data = []
    t0 = time.time()
    for i, r in enumerate(rows):
        e = extract(r, store, {})
        rel = r['relevant']
        data.append(dict(source=e['source'], query_id=e['query_id'], bucket=e['bucket'],
                         qlen=e['qlen'], cands=e['cands'], X=e['X'], a_score=e['a_score'],
                         y=[1 if c['doc_id'] in rel else 0 for c in e['cands']],
                         grade=[rel.get(c['doc_id'], 0) for c in e['cands']]))
        if (i + 1) % 50 == 0:
            print('features', i + 1, '/', len(rows), round(time.time() - t0, 1), 's', flush=True)
    cache.write_text(json.dumps(data))
    print('features seconds', round(time.time() - t0, 1), flush=True)
    return rows, data

def rel_set(d):
    return {c['doc_id'] for c, y in zip(d['cands'], d['y']) if y}

def ranked_a(d):
    top = sorted(d['a_score'], key=lambda doc: (-d['a_score'][doc], doc))
    rest = [c['doc_id'] for c in sorted(d['cands'], key=lambda c: (-rrf(c, 1.0), c['doc_id']))
            if c['doc_id'] not in d['a_score']]
    return top + rest

def ranked_b(d, w_by_bucket):
    w = w_by_bucket[d['bucket']]
    return rank_by_scores(d['cands'], [rrf(c, w) for c in d['cands']])

def agg(data, ranked_list):
    out = {}
    for d, ranked in zip(data, ranked_list):
        a = out.setdefault(d['source'], dict(n=0, r10=0, r30=0, mrr=0.0))
        r10, r30, mrr = metrics(ranked, rel_set(d))
        a['n'] += 1; a['r10'] += r10; a['r30'] += r30; a['mrr'] += mrr
    pooled = dict(n=sum(v['n'] for v in out.values()), r10=sum(v['r10'] for v in out.values()),
                  r30=sum(v['r30'] for v in out.values()),
                  mrr=sum(v['mrr'] for v in out.values()))
    for v in list(out.values()) + [pooled]:
        v['mrr10'] = round(v.pop('mrr') / v['n'], 4) if v['n'] else 0.0
    out['pooled'] = pooled
    return out

def guard_ok(cand_agg, ref_agg):
    for src in ref_agg:
        if src == 'pooled':
            continue
        if cand_agg[src]['r10'] < ref_agg[src]['r10'] - 0.02 * ref_agg[src]['n']:
            return False
    return True

def choose_w(data, ref_agg):
    """Exaustivo por bucket; guarda vs A; empate menor soma de w.
    Bucket <30 queries: w do vizinho elegivel mais proximo x0,5. Longo teto 0,25."""
    counts = {b: sum(1 for d in data if d['bucket'] == b) for b in BUCKETS}
    eligible = [b for b in BUCKETS if counts[b] >= 30]
    grids = {b: ([w for w in W_GRID if w <= 0.25] if b == 'long' else W_GRID) for b in eligible}
    best = None
    for combo in itertools.product(*[grids[b] for b in eligible]) if eligible else [()]:
        w = dict(zip(eligible, combo))
        for b in BUCKETS:
            if b not in w:
                if eligible:
                    nearest = min(eligible, key=lambda e: (abs(BUCKETS.index(e) - BUCKETS.index(b)),
                                                           BUCKETS.index(e)))
                    w[b] = w[nearest] * 0.5
                else:
                    w[b] = 0.5
                if b == 'long':
                    w[b] = min(w[b], 0.25)
        a = agg(data, [ranked_b(d, w) for d in data])
        key = (guard_ok(a, ref_agg), a['pooled']['r10'], -sum(w.values()))
        if best is None or key > best[0]:
            best = (key, dict(w), a)
    return best[1], best[2], counts

def design(data, w_by_bucket):
    Xs, ys, ws = [], [], []
    for d in data:
        w = w_by_bucket[d['bucket']]
        for x, y, g in zip(d['X'], d['y'], d['grade']):
            xx = list(x)
            xx[1] = xx[2] + w * xx[3]  # rrf_weighted com w vigente
            Xs.append(xx); ys.append(y); ws.append(min(g, 2.0) if y else 1.0)
    return np.array(Xs), np.array(ys, dtype=float), np.array(ws)

def fit_logistic(data, w_by_bucket, lam):
    X, y, sw = design(data, w_by_bucket)
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    pos, neg = y.sum(), len(y) - y.sum()
    pos_w = math.sqrt(neg / pos) if pos else 1.0
    sw = sw * np.where(y > 0, pos_w, 1.0)
    sw = sw / sw.mean()
    n_feat = Z.shape[1]
    def obj(theta):
        coef, b = theta[:n_feat], theta[n_feat]
        z = Z @ coef + b
        ll = np.logaddexp(0, z) - y * z
        loss = np.average(ll, weights=sw) + 0.5 * lam * float(coef @ coef)
        p = 1.0 / (1.0 + np.exp(-z))
        grad_coef = Z.T @ (sw * (p - y)) / sw.sum() + lam * coef
        grad_b = np.average(p - y, weights=sw)
        return loss, np.append(grad_coef, grad_b)
    res = minimize(obj, np.zeros(n_feat + 1), jac=True, method='L-BFGS-B',
                   options=dict(maxiter=200))
    return dict(coef=res.x[:n_feat].tolist(), intercept=float(res.x[n_feat]),
                mu=mu.tolist(), sd=sd.tolist(), lam=lam, pos_weight=pos_w,
                n_train_candidates=int(len(y)), n_pos=int(pos), converged=bool(res.success))

def predict_ranked(d, model, w_by_bucket, pool_top50=False):
    w = w_by_bucket[d['bucket']]
    X = np.array([list(x) for x in d['X']], dtype=float)
    X[:, 1] = X[:, 2] + w * X[:, 3]
    Z = (X - np.array(model['mu'])) / np.array(model['sd'])
    scores = Z @ np.array(model['coef']) + model['intercept']
    if pool_top50:
        order_b = sorted(range(len(d['cands'])),
                         key=lambda i: (-rrf(d['cands'][i], w), d['cands'][i]['doc_id']))
        keep = set(order_b[:50])
        scores = np.array([s if i in keep else -1e18 for i, s in enumerate(scores)])
    return rank_by_scores(d['cands'], scores.tolist())

def folds_of(data):
    fold = {}
    for src in sorted({d['source'] for d in data}):
        ids = sorted([d['query_id'] for d in data if d['source'] == src],
                     key=lambda q: hashlib.sha256(q.encode()).hexdigest())
        for i, q in enumerate(ids):
            fold[(src, q)] = i % 5
    return fold

def cv_variant(data, variant):
    """CV externa 5-fold; w e lambda escolhidos so no treino de cada fold
    (lambda por CV interna 4-fold no treino). Retorna ranked OOF + escolhas."""
    fold = folds_of(data)
    oof = [None] * len(data)
    choices = []
    for f in range(5):
        train = [d for d in data if fold[(d['source'], d['query_id'])] != f]
        test_idx = [i for i, d in enumerate(data) if fold[(d['source'], d['query_id'])] == f]
        ref_train = agg(train, [ranked_a(d) for d in train])
        w, _, _ = choose_w(train, ref_train)
        lam = None
        model = None
        if variant in ('C', 'D'):
            inner = folds_of(train)
            # remapeia folds internos para 0..3 por hash (folds_of da 0..4; usa mod 4)
            best = None
            for cand_lam in LAMBDAS:
                inner_oof = [None] * len(train)
                for g in range(4):
                    itr = [d for d in train if inner[(d['source'], d['query_id'])] % 4 != g]
                    ite = [i for i, d in enumerate(train)
                           if inner[(d['source'], d['query_id'])] % 4 == g]
                    m = fit_logistic(itr, w, cand_lam)
                    for i in ite:
                        inner_oof[i] = predict_ranked(train[i], m, w, variant == 'D')
                a = agg(train, inner_oof)
                key = (guard_ok(a, ref_train), a['pooled']['r10'], cand_lam)
                if best is None or key > best[0]:
                    best = (key, cand_lam)
            lam = best[1]
            model = fit_logistic(train, w, lam)
        choices.append(dict(fold=f, w=w, lam=lam))
        for i in test_idx:
            d = data[i]
            if variant == 'B':
                oof[i] = ranked_b(d, w)
            else:
                oof[i] = predict_ranked(d, model, w, variant == 'D')
    return oof, choices

def main():
    t0 = time.time()
    rows, data = load_calib()
    print('calib queries', len(data),
          {s: sum(1 for d in data if d['source'] == s) for s in {d['source'] for d in data}},
          'buckets', {b: sum(1 for d in data if d['bucket'] == b) for b in BUCKETS}, flush=True)
    ref = agg(data, [ranked_a(d) for d in data])
    print('A referencia calib', json.dumps(ref), flush=True)
    results = dict(n=len(data), reference_A=ref, variants={})
    cv = {}
    for variant in ('B', 'C', 'D'):
        oof, choices = cv_variant(data, variant)
        a = agg(data, oof)
        cv[variant] = a
        results['variants'][variant] = dict(cv=a, choices=choices,
                                            guard_ok=guard_ok(a, ref))
        print(variant, 'CV', json.dumps(a), 'guard', guard_ok(a, ref),
              'choices', choices, flush=True)
    # selecao: guarda + maior pooled CV; empate mais simples B<D<C
    order = {'B': 0, 'D': 1, 'C': 2}
    eligible = [v for v in ('B', 'C', 'D') if guard_ok(cv[v], ref)]
    winner = None
    if eligible:
        winner = sorted(eligible, key=lambda v: (-cv[v]['pooled']['r10'], order[v]))[0]
    liberado = bool(winner and cv[winner]['pooled']['r10'] > ref['pooled']['r10'])
    results['winner'] = winner
    results['test_liberado'] = liberado
    print('winner', winner, 'test_liberado', liberado, flush=True)
    if liberado:
        w_final, b_agg, counts = choose_w(data, ref)
        frozen = dict(variant=winner, w_by_bucket=w_final, bucket_counts=counts,
                      feature_names=FEATURE_NAMES, calib_reference_A=ref,
                      calib_cv=cv[winner])
        if winner in ('C', 'D'):
            # lambda final por CV 5-fold em toda a calibracao (mesmos folds)
            fold = folds_of(data)
            best = None
            for cand_lam in LAMBDAS:
                oof = [None] * len(data)
                for f in range(5):
                    train = [d for d in data if fold[(d['source'], d['query_id'])] != f]
                    m = fit_logistic(train, w_final, cand_lam)
                    for i, d in enumerate(data):
                        if fold[(d['source'], d['query_id'])] == f:
                            oof[i] = predict_ranked(d, m, w_final, winner == 'D')
                a = agg(data, oof)
                key = (guard_ok(a, ref), a['pooled']['r10'], cand_lam)
                print('lambda final', cand_lam, json.dumps(a), flush=True)
                if best is None or key > best[0]:
                    best = (key, cand_lam, a)
            frozen['lam'] = best[1]
            frozen['lambda_cv'] = best[2]
            frozen['model'] = fit_logistic(data, w_final, best[1])
        (OUT / 'frozen-model.json').write_text(json.dumps(frozen, indent=1))
        results['frozen'] = {k: v for k, v in frozen.items() if k != 'model'}
        if 'model' in frozen:
            results['frozen']['coef'] = dict(zip(FEATURE_NAMES,
                                                 [round(c, 4) for c in frozen['model']['coef']]))
            results['frozen']['intercept'] = frozen['model']['intercept']
    results['seconds'] = round(time.time() - t0, 1)
    (OUT / 'calib-results.json').write_text(json.dumps(results, indent=1))
    print('CALIB_DONE', json.dumps(results, indent=1), flush=True)

if __name__ == '__main__':
    main()
