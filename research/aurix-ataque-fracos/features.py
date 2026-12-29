#!/usr/bin/env python3
"""Features fixas do PREREG.md (19 features + score referencia A).
Usado identico em calibracao (dev) e na avaliacao final unica (selado)."""
import math, re, sqlite3, unicodedata
from collections import Counter
from pathlib import Path

HOME = Path.home()
MAIN = HOME / "workspace/aurix-corpus-maximo-ingestao"
SHORTS = HOME / "workspace/aurix-curtos-pipeline-9m"
TOKEN = re.compile(r"[a-z0-9]+")
STOP = set('the of and a an in to is was for on with as by at from or be are were it its this that these those which who whom what when where why how do does did can could should would may might not no yes if then than so such into about between through after before during each other some any all'.split())
FEATURE_NAMES = [
    'rrf_equal', 'rrf_weighted', 'inv_rank_main', 'inv_rank_shorts', 'is_shorts',
    'cos_char_full', 'cos_word_full', 'cos_word_title', 'cos_char_title',
    'title_coverage', 'phrase_in_title', 'phrase_in_text', 'text_coverage',
    'log_len_text', 'log_len_title', 'log_qlen',
    'title_cov_x_short_q', 'is_shorts_x_log_qlen', 'cos_word_x_log_qlen']

def norm_text(t):
    t = unicodedata.normalize('NFKC', t or '').lower()
    return re.sub(r'\s+', ' ', t).strip()

def char_ngrams(t):
    t = norm_text(t)
    c = Counter()
    for n in (3, 4, 5):
        for i in range(len(t) - n + 1):
            c[t[i:i + n]] += 1
    return c

def word_tokens(t):
    return Counter(w for w in TOKEN.findall(norm_text(t)) if w not in STOP)

def content_tokens(t):
    return [w for w in TOKEN.findall(norm_text(t)) if w not in STOP]

def bucket_of(qlen):
    return 'short' if qlen <= 6 else ('medium' if qlen <= 16 else 'long')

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
        if len(qv) < len(dv):
            scores.append(sum(w * dv.get(t, 0.0) for t, w in qv.items()))
        else:
            scores.append(sum(w * qv.get(t, 0.0) for t, w in dv.items()))
    return scores

class TextStore:
    def __init__(self):
        self.db_main = sqlite3.connect(f"file:{MAIN}/corpus.sqlite?mode=ro", uri=True)
        self.db_main.execute('PRAGMA cache_size=-100000')
        self.db_shorts = sqlite3.connect(f"file:{SHORTS}/shorts.sqlite?mode=ro", uri=True)
        self.db_shorts.execute('PRAGMA cache_size=-50000')
    def get(self, layer, rid):
        db = self.db_main if layer == 'main' else self.db_shorts
        row = db.execute('SELECT title, text FROM fts WHERE rowid=?', (rid,)).fetchone()
        return (row[0] or '', row[1] or '') if row else ('', '')

def candidates_of(row):
    """Uniao top-100+top-100. row: main/shorts = [[doc_id,rowid],...]"""
    cand = {}
    for layer in ('main', 'shorts'):
        for i, (doc_id, rid) in enumerate(row[layer]):
            c = cand.setdefault(doc_id, dict(doc_id=doc_id, layer=layer, rid=rid,
                                             rank_main=None, rank_shorts=None))
            c['rank_' + layer] = i + 1
            if layer == 'main':
                c['layer'], c['rid'] = layer, rid
    return list(cand.values())

def rrf(c, w_shorts=1.0):
    s = 0.0
    if c['rank_main']:
        s += 1.0 / (60 + c['rank_main'])
    if c['rank_shorts']:
        s += w_shorts / (60 + c['rank_shorts'])
    return s

def extract(row, store, w_by_bucket):
    """Retorna dict com candidatos, X (lista de listas, ordem FEATURE_NAMES),
    bucket, qlen e a_score (referencia A, top-50 fundido igual)."""
    query = row['query']
    qtokens = content_tokens(query)
    qlen = len(qtokens)
    bucket = bucket_of(qlen)
    w = w_by_bucket.get(bucket, 1.0)
    cands = candidates_of(row)
    titles, texts = [], []
    for c in cands:
        title, text = store.get(c['layer'], c['rid'])
        titles.append(title); texts.append(text)
    full = [t + ' ' + x for t, x in zip(titles, texts)]
    cos_char = tfidf_cosine(char_ngrams(query), [char_ngrams(t) for t in full])
    cos_word = tfidf_cosine(word_tokens(query), [word_tokens(t) for t in full])
    cos_word_title = tfidf_cosine(word_tokens(query), [word_tokens(t) for t in titles])
    cos_char_title = tfidf_cosine(char_ngrams(query), [char_ngrams(t) for t in titles])
    qset = set(qtokens)
    phrase = norm_text(query)
    log_qlen = math.log1p(qlen)
    X = []
    for i, c in enumerate(cands):
        title_tokens = set(content_tokens(titles[i]))
        text_tokens = set(content_tokens(full[i]))
        title_cov = len(qset & title_tokens) / len(qset) if qset else 0.0
        text_cov = len(qset & text_tokens) / len(qset) if qset else 0.0
        is_shorts = 1.0 if c['layer'] == 'shorts' else 0.0
        X.append([
            rrf(c, 1.0), rrf(c, w),
            1.0 / (60 + c['rank_main']) if c['rank_main'] else 0.0,
            1.0 / (60 + c['rank_shorts']) if c['rank_shorts'] else 0.0,
            is_shorts, cos_char[i], cos_word[i], cos_word_title[i], cos_char_title[i],
            title_cov,
            1.0 if phrase and phrase in norm_text(titles[i]) else 0.0,
            1.0 if phrase and phrase in norm_text(texts[i]) else 0.0,
            text_cov, math.log1p(len(texts[i])), math.log1p(len(titles[i])), log_qlen,
            title_cov * (1.0 if qlen <= 6 else 0.0),
            is_shorts * log_qlen, cos_word[i] * log_qlen])
    # Referencia A: top-50 do fundido igual, IDF so sobre esse subconjunto
    order_equal = sorted(range(len(cands)), key=lambda i: (-rrf(cands[i], 1.0), cands[i]['doc_id']))
    top50 = order_equal[:50]
    a_char = tfidf_cosine(char_ngrams(query), [char_ngrams(full[i]) for i in top50])
    a_word = tfidf_cosine(word_tokens(query), [word_tokens(full[i]) for i in top50])
    a_score = {}
    for pos, i in enumerate(top50):
        a_score[cands[i]['doc_id']] = 0.7 * (0.6 * a_char[pos] + 0.4 * a_word[pos]) + 0.3 * (1.0 - pos / 50.0)
    return dict(source=row['source'], query_id=row['query_id'], bucket=bucket, qlen=qlen,
                cands=cands, X=X, a_score=a_score, order_equal=order_equal)

def rank_by_scores(cands, scores):
    order = sorted(range(len(cands)), key=lambda i: (-scores[i], cands[i]['doc_id']))
    return [cands[i]['doc_id'] for i in order]

def metrics(ranked_ids, rel_set):
    hits = [i for i, d in enumerate(ranked_ids) if d in rel_set]
    return (1 if hits and hits[0] < 10 else 0,
            1 if hits and hits[0] < 30 else 0,
            1.0 / (hits[0] + 1) if hits and hits[0] < 10 else 0.0)
