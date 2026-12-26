#!/usr/bin/env python3
"""Rerank top-50 da lista fundida: TF-IDF char 3-5 + palavra, formula fixa do PREREG.
Triagem de tempo em 70 queries (todas as 10a) antes do completo; formula nao muda."""
import json, math, re, sqlite3, time, unicodedata
from collections import Counter
from pathlib import Path

MAIN = Path.home() / "workspace/aurix-corpus-maximo-ingestao"
OUT = Path.home() / "workspace/aurix-curtos-pipeline-9m"
TOKEN = re.compile(r'[a-z0-9]+')
STOP = set('the of and a an in to is was for on with as by at from or be are were it its this that these those which who whom what when where why how do does did can could should would may might not no yes if then than so such into about between through after before during each other some any all'.split())

def norm_text(t):
    t = unicodedata.normalize('NFKC', t or '').lower()
    return re.sub(r'\s+', ' ', t).strip()

def char_ngrams(t):
    t = norm_text(t)
    c = Counter()
    for n in (3, 4, 5):
        for i in range(len(t) - n + 1):
            c[t[i:i+n]] += 1
    return c

def word_tokens(t):
    return Counter(w for w in TOKEN.findall(norm_text(t)) if w not in STOP)

def tfidf_cosine(query_counter, doc_counters):
    n_docs = len(doc_counters)
    df = Counter()
    for dc in doc_counters:
        for term in dc:
            df[term] += 1
    def vec(counter):
        v = {}
        for term, tf in counter.items():
            idf = math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 1.0
            v[term] = (1.0 + math.log(tf)) * idf
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {k: x / norm for k, x in v.items()}
    qv = vec(query_counter)
    scores = []
    for dc in doc_counters:
        dv = vec(dc)
        # itera o menor
        if len(qv) < len(dv):
            scores.append(sum(w * dv.get(t, 0.0) for t, w in qv.items()))
        else:
            scores.append(sum(w * qv.get(t, 0.0) for t, w in dv.items()))
    return scores

def rerank_query(r, db_main, db_shorts):
    top50 = r['fused'][:50]
    texts = []
    for doc_id, layer, rid in top50:
        db = db_main if layer == 'main' else db_shorts
        row = db.execute('SELECT title, text FROM fts WHERE rowid=?', (rid,)).fetchone()
        texts.append((row[0] + ' ' + row[1]) if row else doc_id)
    char_scores = tfidf_cosine(char_ngrams(r['query']), [char_ngrams(t) for t in texts])
    word_scores = tfidf_cosine(word_tokens(r['query']), [word_tokens(t) for t in texts])
    scored = []
    for i, (doc_id, layer, rid) in enumerate(top50):
        rerank = 0.6 * char_scores[i] + 0.4 * word_scores[i]
        final = 0.7 * rerank + 0.3 * (1.0 - i / 50.0)
        scored.append((doc_id, final))
    scored.sort(key=lambda x: (-x[1], x[0]))
    return [d for d, _ in scored] + [d for d, _, _ in r['fused'][50:]]

def metrics(ranked_ids, rel):
    hits = [i for i, d in enumerate(ranked_ids) if d in rel]
    return (1 if hits and hits[0] < 10 else 0,
            1 if hits and hits[0] < 30 else 0,
            1.0 / (hits[0] + 1) if hits and hits[0] < 10 else 0.0)

def main():
    rows = [json.loads(l) for l in open(OUT / 'per-query.jsonl')]
    db_main = sqlite3.connect(f"file:{MAIN}/corpus.sqlite?mode=ro", uri=True)
    db_main.execute('PRAGMA cache_size=-250000'); db_main.execute('PRAGMA mmap_size=8589934592')
    db_shorts = sqlite3.connect(f"file:{OUT}/shorts.sqlite?mode=ro", uri=True)
    db_shorts.execute('PRAGMA cache_size=-100000')
    # triagem de tempo: 70 queries, so tempo (acerto da fatia nao ajusta nada)
    triage = rows[::10]
    t0 = time.time()
    for r in triage:
        rerank_query(r, db_main, db_shorts)
    triage_s = time.time() - t0
    extrap = triage_s / len(triage) * len(rows)
    print(f'TRIAGE n={len(triage)} seconds={triage_s:.1f} extrapolated_full={extrap:.1f}', flush=True)
    if extrap > 1800:
        out = dict(viavel=False, triage_n=len(triage), triage_seconds=round(triage_s, 1),
                   extrapolated_seconds=round(extrap, 1),
                   motivo='tempo extrapolado >30min CPU local (limite do PREREG)')
        (OUT / 'rerank-results.json').write_text(json.dumps(out, indent=1))
        print('RERANK_INFEASIBLE', out, flush=True); return
    t0 = time.time(); agg = {}; per_query = []
    for r in rows:
        ranked = rerank_query(r, db_main, db_shorts)
        rel = set(r['relevant_after'])
        r10, r30, mrr = metrics(ranked, rel)
        f10, f30, fmrr = metrics([d for d, _, _ in r['fused']], rel)
        a = agg.setdefault(r['source'], dict(n=0, rerank10=0, rerank30=0, rerank_mrr=0.0,
                                             fused10=0, fused30=0, fused_mrr=0.0))
        a['n'] += 1; a['rerank10'] += r10; a['rerank30'] += r30; a['rerank_mrr'] += mrr
        a['fused10'] += f10; a['fused30'] += f30; a['fused_mrr'] += fmrr
        per_query.append(dict(source=r['source'], query_id=r['query_id'], reranked=ranked[:30],
                              r10=r10, r30=r30, fused10=f10, fused30=f30))
    with open(OUT / 'per-query-rerank.jsonl', 'w') as fh:
        for p in per_query:
            fh.write(json.dumps(p, ensure_ascii=False) + '\n')
    out = {}
    for name, a in agg.items():
        out[name] = dict(n=a['n'], rerank10=a['rerank10'], rerank30=a['rerank30'],
                         rerank10_rate=round(a['rerank10'] / a['n'], 4),
                         rerank30_rate=round(a['rerank30'] / a['n'], 4),
                         rerank_mrr10=round(a['rerank_mrr'] / a['n'], 4),
                         fused10=a['fused10'], fused30=a['fused30'],
                         fused_mrr10=round(a['fused_mrr'] / a['n'], 4))
    pooled = dict(n=sum(v['n'] for v in out.values()),
                  rerank10=sum(v['rerank10'] for v in out.values()),
                  rerank30=sum(v['rerank30'] for v in out.values()),
                  fused10=sum(v['fused10'] for v in out.values()),
                  fused30=sum(v['fused30'] for v in out.values()))
    out['pooled'] = pooled
    out['viavel'] = True
    out['triage_n'] = len(triage); out['triage_seconds'] = round(triage_s, 1)
    out['extrapolated_seconds'] = round(extrap, 1)
    out['seconds_full'] = round(time.time() - t0, 1)
    out['formula'] = '0.7*(0.6*cos_char3-5_tfidf + 0.4*cos_word_tfidf) + 0.3*(1-(rank_fundido-1)/50), top50 fundido'
    crit = dict(
        recall10_rerank_min_fundido_mais_7=pooled['rerank10'] >= pooled['fused10'] + 7,
        nenhum_conjunto_cai_mais_2pp=all(
            out[s]['rerank10'] >= out[s]['fused10'] - (6 if s == 'hotpotqa' else 4)
            for s in ('hotpotqa', 'dbpedia-entity', 'arguana')))
    crit['PASS_rerank'] = all(crit.values())
    out['criterios_prereg'] = crit
    (OUT / 'rerank-results.json').write_text(json.dumps(out, indent=1))
    print('RERANK', json.dumps(out, indent=1), flush=True)

if __name__ == '__main__':
    main()
