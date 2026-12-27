"""Configuração única e fusão RRF BM25+e5 (dev congelado, sem gate).

Same-lang: RRF w_e5=0.8, k=60. Cross-lang: e5 puro (w_e5=1.0).
Absent/abstenção: limitação declarada, sem promessa 95/95.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class RetrievalConfig:
    same_lang_w_e5: float = 0.8
    cross_lang_w_e5: float = 1.0
    k: int = 60
    absent_limitation: str = "absent detection not validated at 95/95"

CONFIG = RetrievalConfig()

def weight_e5(query_lang=None, corpus_lang=None, config=CONFIG):
    if query_lang and corpus_lang and query_lang != corpus_lang:
        return config.cross_lang_w_e5
    return config.same_lang_w_e5

def rrf_fuse(bm25, e5, query_lang=None, corpus_lang=None, config=CONFIG):
    w = weight_e5(query_lang, corpus_lang, config)
    scores = {}
    for rank, doc in enumerate(bm25, 1):
        scores[doc] = scores.get(doc, 0.0) + (1 - w) / (config.k + rank)
    for rank, doc in enumerate(e5, 1):
        scores[doc] = scores.get(doc, 0.0) + w / (config.k + rank)
    return [d for d, _ in sorted(scores.items(), key=lambda x: (-x[1], str(x[0])))]
