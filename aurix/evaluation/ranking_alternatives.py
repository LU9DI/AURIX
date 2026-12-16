"""Candidate-generation and ranking alternatives, measured not promoted.

Why this exists: on the frozen BEIR NFCorpus holdout
(docs/BEIR_NFCORPUS_HOLDOUT.md) 95/200 queries return zero documents
under AND candidate generation, so no ranking can order what was
never retrieved. This module measures the alternatives named there
and in docs/RANKING_ALTERNATIVES_HOLDOUT.md -- progressive AND->OR
relaxation, partial AND, fallbacks, stopword/stem handling, field
weights, coordination, TF-IDF cosine, Dirichlet LM, RRF, phrase
bonus and pseudo-relevance feedback -- on the same frozen holdout.

Containment: nothing here changes ``ContentIndex.search``, its
default ``ranking="current"``, or any gate. BM25 stays opt-in and
unpromoted; every variant is an experiment whose numbers are
evidence for a maintainer decision, and the reserved 123 test
queries stay untouched for one confirmation of a single
pre-registered variant. The index below replicates the semantics
read in ``aurix/content_index.py`` (accent/case-folded tokens,
title tf x10 by default, insertion-order tie-break, current/idf/
bm25 scoring) so variants can change candidate generation and
field weighting without touching the product index; a test pins
the AND baselines against ``ContentIndex`` itself.
"""

from __future__ import annotations

import collections
import math
import random
import re
import statistics
import time
import unicodedata
from typing import Any, Callable

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

# Small fixed English stop list, declared before measuring; not
# tuned on the holdout. Queries that become empty keep their terms.
STOPWORDS = frozenset(
    "a an the and or of to in on for with is are was were be been "
    "does do did what which who whom how when where why can could "
    "should would may might than then that this these those it its "
    "as at by from into about between through during before after "
    "above below under over again further once here there all any "
    "both each few more most other some such no nor not only own "
    "same so too very".split())

CANDIDATE_MODES = (
    "and", "or", "partial_n-1", "partial_half", "partial_2",
    "fallback_or", "fallback_n-1_or", "drop_oov_and",
    "fallback_drop_common", "progressive_tier",
    "progressive_until10",
)
RANKINGS = (
    "current", "idf", "bm25", "bm25coord", "bm25coord2",
    "tfidf_cos", "lm_dirichlet", "rrf_current_bm25",
    "bm25_phrase", "prf_bm25",
)


def tokens(text: str) -> list[str]:
    """Same accent/case folding as aurix.content_index._tokens."""
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def stem_lite(term: str) -> str:
    """Crude suffix stripper, declared before measuring.

    Not a linguistic stemmer: it only tests whether conflating
    common English inflections helps candidate generation.
    """
    for suffix, cut in (("ingly", 5), ("edly", 4), ("ing", 3),
                        ("ies", 2), ("ied", 2), ("es", 2),
                        ("ed", 2), ("ly", 2), ("s", 1)):
        if term.endswith(suffix) and len(term) - cut >= 3:
            return term[:-cut] + ("y" if suffix in ("ies", "ied")
                                  else "")
    return term


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


class AlternativeIndex:
    """Inverted index over entries with id/title/body dicts."""

    def __init__(self, entries: list[dict], *,
                 title_weight: int = 10,
                 transform: Callable[[str], str] | None = None):
        if not entries:
            raise ValueError("entries must be non-empty")
        if type(title_weight) is not int or title_weight < 0:
            raise ValueError("title_weight must be an int >= 0")
        self.title_weight = title_weight
        self.transform = transform or (lambda t: t)
        self.ids: list[str] = []
        self.postings: dict[str, dict[int, int]] = {}
        self.title_tf: dict[str, dict[int, int]] = {}
        self.body_tf: dict[str, dict[int, int]] = {}
        self.lengths: list[int] = []
        self.token_lists: list[list[str]] = []
        self.collection_freq: collections.Counter = collections.Counter()
        seen: set[str] = set()
        for entry in entries:
            doc_id = str(entry["id"])
            if doc_id in seen:
                raise ValueError(f"duplicate entry id: {doc_id}")
            seen.add(doc_id)
            i = len(self.ids)
            self.ids.append(doc_id)
            title_tokens = [self.transform(t)
                            for t in tokens(entry.get("title") or "")]
            body_tokens = [self.transform(t)
                           for t in tokens(entry.get("body") or "")]
            self.token_lists.append(title_tokens + body_tokens)
            self.lengths.append(len(title_tokens) + len(body_tokens))
            for term, count in collections.Counter(title_tokens).items():
                self.title_tf.setdefault(term, {})[i] = count
                posting = self.postings.setdefault(term, {})
                posting[i] = posting.get(i, 0) + title_weight * count
            for term, count in collections.Counter(body_tokens).items():
                self.body_tf.setdefault(term, {})[i] = count
                posting = self.postings.setdefault(term, {})
                posting[i] = posting.get(i, 0) + count
            self.collection_freq.update(title_tokens + body_tokens)
        self.n = len(self.ids)
        self.avgdl = sum(self.lengths) / self.n
        self.total_tokens = sum(self.lengths)
        self._doc_norms: dict[int, float] = {}

    def idf(self, term: str) -> float:
        df = len(self.postings.get(term, {}))
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def query_terms(self, query: str, *, stopwords: bool = False,
                    stem: bool = False,
                    dedup: bool = True) -> list[str]:
        terms = tokens(query)
        if stem:
            terms = [stem_lite(t) for t in terms]
        if dedup:
            terms = _unique(terms)
        if stopwords:
            kept = [t for t in terms if t not in STOPWORDS]
            terms = kept or terms
        return terms

    def _match_counts(self, terms: list[str]) -> collections.Counter:
        counts: collections.Counter = collections.Counter()
        for term in terms:
            counts.update(self.postings.get(term, {}).keys())
        return counts

    def candidates(self, terms: list[str], mode: str) -> set[int]:
        """Candidate set for one mode; progressive_tier is tiered
        ranking, so its candidate set is the OR union."""
        if mode not in CANDIDATE_MODES:
            raise ValueError(f"unknown candidate mode: {mode}")
        if not terms:
            return set()
        sets = [set(self.postings.get(t, {})) for t in terms]
        if mode == "and":
            return set.intersection(*sets) if all(sets) else set()
        if mode in ("or", "progressive_tier"):
            return set.union(*sets)
        if mode in ("partial_n-1", "partial_half", "partial_2"):
            need = {"partial_n-1": max(1, len(terms) - 1),
                    "partial_half": max(1, math.ceil(len(terms) / 2)),
                    "partial_2": min(2, len(terms))}[mode]
            return {i for i, c in self._match_counts(terms).items()
                    if c >= need}
        if mode == "fallback_or":
            return self.candidates(terms, "and") or \
                self.candidates(terms, "or")
        if mode == "fallback_n-1_or":
            return (self.candidates(terms, "and")
                    or self.candidates(terms, "partial_n-1")
                    or self.candidates(terms, "or"))
        if mode == "drop_oov_and":
            kept = [t for t in terms if self.postings.get(t)]
            return self.candidates(kept, "and") if kept else set()
        if mode == "fallback_drop_common":
            exact = self.candidates(terms, "and")
            if exact or len(terms) < 2:
                return exact
            drop = max(terms,
                       key=lambda t: len(self.postings.get(t, {})))
            return self.candidates(
                [t for t in terms if t != drop], "and")
        # progressive_until10: relax the required match count from
        # all terms down to 1 until at least 10 candidates exist.
        counts = self._match_counts(terms)
        for need in range(len(terms), 0, -1):
            found = {i for i, c in counts.items() if c >= need}
            if len(found) >= 10 or need == 1:
                return found
        return set()

    def _scores(self, terms: list[str], cand: set[int],
                ranking: str, k1: float, b: float) -> dict[int, float]:
        postings = [self.postings.get(t, {}) for t in terms]
        weights = [self.idf(t) for t in terms]
        out: dict[int, float] = {}
        if ranking == "current":
            for i in cand:
                out[i] = sum(p.get(i, 0) for p in postings)
        elif ranking == "idf":
            for i in cand:
                out[i] = round(sum(
                    w * (1 + math.log(p[i]))
                    for w, p in zip(weights, postings) if i in p), 4)
        elif ranking in ("bm25", "bm25coord", "bm25coord2"):
            for i in cand:
                norm = k1 * (1 - b + b * self.lengths[i] / self.avgdl) \
                    if self.avgdl else k1
                score = sum(w * p[i] * (k1 + 1) / (p[i] + norm)
                            for w, p in zip(weights, postings)
                            if i in p)
                if ranking != "bm25":
                    matched = sum(1 for p in postings if i in p)
                    share = matched / len(terms)
                    score *= share if ranking == "bm25coord" \
                        else share * share
                out[i] = round(score, 4)
        elif ranking == "tfidf_cos":
            query_norm = math.sqrt(sum(w * w for w in weights)) or 1.0
            for i in cand:
                numerator = sum(w * w * (1 + math.log(p[i]))
                                for w, p in zip(weights, postings)
                                if i in p)
                out[i] = numerator / query_norm / self._doc_norm(i)
        elif ranking == "lm_dirichlet":
            mu = 2000.0
            for i in cand:
                score = 0.0
                for term in terms:
                    if not self.collection_freq.get(term):
                        continue  # OOV: identical for every doc
                    tf = (self.title_tf.get(term, {}).get(i, 0)
                          + self.body_tf.get(term, {}).get(i, 0))
                    pc = self.collection_freq[term] / self.total_tokens
                    score += math.log((tf + mu * pc)
                                      / (self.lengths[i] + mu))
                out[i] = round(score, 6)
        elif ranking == "bm25_phrase":
            base = self._scores(terms, cand, "bm25", k1, b)
            bigrams = list(zip(terms, terms[1:]))
            wanted = set(terms)
            for i in cand:
                positions: dict[str, set[int]] = {
                    t: set() for t in wanted}
                for j, tok in enumerate(self.token_lists[i]):
                    if tok in positions:
                        positions[tok].add(j)
                hits = sum(1 for a, nxt in bigrams
                           if any(j + 1 in positions[nxt]
                                  for j in positions[a]))
                out[i] = round(base[i] * (1 + 0.5 * hits), 4)
        else:
            raise ValueError(f"unknown ranking: {ranking}")
        return out

    def _doc_norm(self, i: int) -> float:
        if i not in self._doc_norms:
            counts = collections.Counter(self.token_lists[i])
            self._doc_norms[i] = math.sqrt(sum(
                ((1 + math.log(c)) * self.idf(t)) ** 2
                for t, c in counts.items())) or 1.0
        return self._doc_norms[i]

    def _order(self, terms: list[str], cand: set[int],
               ranking: str, k1: float, b: float) -> list[int]:
        if ranking == "rrf_current_bm25":
            fused: collections.Counter = collections.Counter()
            for base in ("current", "bm25"):
                for rank, i in enumerate(
                        self._order(terms, cand, base, k1, b)):
                    fused[i] += 1 / (60 + rank + 1)
            return sorted(cand, key=lambda i: (-fused[i], i))
        if ranking == "prf_bm25":
            first = self._order(terms, cand, "bm25", k1, b)[:5]
            aggregate: collections.Counter = collections.Counter()
            for i in first:
                for term, count in collections.Counter(
                        self.token_lists[i]).items():
                    if term not in terms and term not in STOPWORDS \
                            and len(term) > 2:
                        aggregate[term] += count * self.idf(term)
            expanded = terms + [t for t, _ in aggregate.most_common(5)]
            wider = self.candidates(expanded, "or")
            return self._order(expanded, wider, "bm25", k1, b)
        scores = self._scores(terms, cand, ranking, k1, b)
        return sorted(cand, key=lambda i: (-scores[i], i))

    def search(self, query: str, *, mode: str = "and",
               ranking: str = "current", limit: int = 100,
               stopwords: bool = False, stem: bool = False,
               dedup_terms: bool = True, k1: float = 1.2,
               b: float = 0.75) -> list[str]:
        """Ranked doc ids for one variant. Experiment only: the
        product default stays ContentIndex AND + current."""
        if ranking not in RANKINGS:
            raise ValueError(f"unknown ranking: {ranking}")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an int in 1..1000")
        terms = self.query_terms(query, stopwords=stopwords,
                                 stem=stem, dedup=dedup_terms)
        if not terms:
            return []
        cand = self.candidates(terms, mode)
        if not cand:
            return []
        if mode == "progressive_tier":
            # AND tier first, then (n-1)-match, ... then 1-match;
            # ranking only orders inside a tier. Preserves exact
            # matches at the top while never returning empty when
            # any term matches.
            counts = self._match_counts(terms)
            tiers: dict[int, set[int]] = collections.defaultdict(set)
            for i in cand:
                tiers[counts[i]].add(i)
            order: list[int] = []
            for matched in sorted(tiers, reverse=True):
                order.extend(self._order(terms, tiers[matched],
                                         ranking, k1, b))
            return [self.ids[i] for i in order[:limit]]
        order = self._order(terms, cand, ranking, k1, b)
        return [self.ids[i] for i in order[:limit]]


# Variant registry: name -> kwargs for AlternativeIndex/search.
# Declared as a set before measuring; combos of individual winners
# are labelled exploratory in the doc and are not a recommendation.
VARIANTS: dict[str, dict[str, Any]] = {
    "and_current": {"mode": "and", "ranking": "current",
                    "dedup_terms": False},
    "and_idf": {"mode": "and", "ranking": "idf",
                "dedup_terms": False},
    "and_bm25": {"mode": "and", "ranking": "bm25",
                 "dedup_terms": False},
    "or_current": {"mode": "or", "ranking": "current"},
    "or_idf": {"mode": "or", "ranking": "idf"},
    "or_bm25": {"mode": "or", "ranking": "bm25"},
    "or_bm25coord": {"mode": "or", "ranking": "bm25coord"},
    "or_bm25coord2": {"mode": "or", "ranking": "bm25coord2"},
    "partial_n-1_bm25": {"mode": "partial_n-1", "ranking": "bm25"},
    "partial_half_bm25": {"mode": "partial_half",
                          "ranking": "bm25"},
    "partial_2_bm25": {"mode": "partial_2", "ranking": "bm25"},
    "fallback_or_bm25": {"mode": "fallback_or", "ranking": "bm25"},
    "fallback_n-1_or_bm25": {"mode": "fallback_n-1_or",
                             "ranking": "bm25"},
    "drop_oov_and_bm25": {"mode": "drop_oov_and",
                          "ranking": "bm25"},
    "fallback_drop_common_bm25": {"mode": "fallback_drop_common",
                                  "ranking": "bm25"},
    "progressive_tier_current": {"mode": "progressive_tier",
                                 "ranking": "current"},
    "progressive_tier_idf": {"mode": "progressive_tier",
                             "ranking": "idf"},
    "progressive_tier_bm25": {"mode": "progressive_tier",
                              "ranking": "bm25"},
    "progressive_until10_current": {"mode": "progressive_until10",
                                    "ranking": "current"},
    "progressive_until10_bm25": {"mode": "progressive_until10",
                                 "ranking": "bm25"},
    "or_bm25_stop": {"mode": "or", "ranking": "bm25",
                     "stopwords": True},
    "and_bm25_stop": {"mode": "and", "ranking": "bm25",
                      "stopwords": True},
    "or_bm25_stem": {"mode": "or", "ranking": "bm25", "stem": True,
                     "index_transform": "stem"},
    "and_bm25_stem": {"mode": "and", "ranking": "bm25",
                      "stem": True, "index_transform": "stem"},
    "or_bm25_title1": {"mode": "or", "ranking": "bm25",
                       "title_weight": 1},
    "or_bm25_title3": {"mode": "or", "ranking": "bm25",
                       "title_weight": 3},
    "or_bm25_k09b04": {"mode": "or", "ranking": "bm25",
                       "k1": 0.9, "b": 0.4},
    "or_bm25_k20b10": {"mode": "or", "ranking": "bm25",
                       "k1": 2.0, "b": 1.0},
    "or_tfidf_cos": {"mode": "or", "ranking": "tfidf_cos"},
    "or_lm_dirichlet": {"mode": "or", "ranking": "lm_dirichlet"},
    "or_rrf_cur_bm25": {"mode": "or",
                        "ranking": "rrf_current_bm25"},
    "or_bm25_phrase": {"mode": "or", "ranking": "bm25_phrase"},
    "or_bm25_prf": {"mode": "or", "ranking": "prf_bm25"},
    # Exploratory stacks of individual winners (holdout-selected,
    # so their deltas are optimistic until confirmed elsewhere).
    "or_bm25_stop_stem_title1": {
        "mode": "or", "ranking": "bm25", "stopwords": True,
        "stem": True, "index_transform": "stem", "title_weight": 1},
    "progressive_tier_bm25_stop_stem_title1": {
        "mode": "progressive_tier", "ranking": "bm25",
        "stopwords": True, "stem": True,
        "index_transform": "stem", "title_weight": 1},
}


def _per_query_metrics(ranked: list[list[str]],
                       queries: list[dict]) -> dict[str, Any]:
    ndcg, rr = [], []
    top1 = zero = 0
    for ids, query in zip(ranked, queries):
        qrels = query["qrels"]
        dcg = sum(qrels.get(i, 0) / math.log2(k + 2)
                  for k, i in enumerate(ids[:10]))
        ideal = sorted(qrels.values(), reverse=True)[:10]
        idcg = sum(g / math.log2(k + 2) for k, g in enumerate(ideal))
        ndcg.append(dcg / idcg if idcg else 0.0)
        first = next((k for k, i in enumerate(ids)
                      if qrels.get(i, 0) >= 2), None)
        rr.append(0.0 if first is None else 1 / (first + 1))
        top1 += bool(ids) and qrels.get(ids[0], 0) == 2
        zero += not ids
    return {"ndcg10_per_query": ndcg, "rr_per_query": rr,
            "ndcg10": round(statistics.mean(ndcg), 4),
            "mrr_grade2": round(statistics.mean(rr), 4),
            "top1_grade2": top1, "zero_queries": zero,
            "queries": len(queries)}


def paired_bootstrap(candidate: list[float], baseline: list[float],
                     *, resamples: int = 10000,
                     seed: int = 20261216) -> dict[str, Any]:
    """Paired mean delta with bootstrap CI95 and win/loss/tie."""
    if len(candidate) != len(baseline) or not candidate:
        raise ValueError("paired series must be equal and non-empty")
    deltas = [a - b for a, b in zip(candidate, baseline)]
    rng = random.Random(seed)
    n = len(deltas)
    means = sorted(
        sum(rng.choices(deltas, k=n)) / n
        for _ in range(resamples))
    wins = sum(d > 1e-9 for d in deltas)
    losses = sum(d < -1e-9 for d in deltas)
    return {"delta": round(statistics.mean(deltas), 4),
            "ci95": [round(means[int(0.025 * resamples)], 4),
                     round(means[min(resamples - 1,
                                     int(0.975 * resamples))], 4)],
            "wins": wins, "losses": losses,
            "ties": n - wins - losses}


def pooling(ranked_by_variant: dict[str, list[list[str]]],
            queries: list[dict], *, depth: int = 10) -> dict:
    """Union-of-top-depth pool coverage; invents no judgments."""
    sizes, judged, recall1, recall2 = [], [], [], []
    unique: collections.Counter = collections.Counter()
    names = list(ranked_by_variant)
    for qi, query in enumerate(queries):
        tops = {name: ranked_by_variant[name][qi][:depth]
                for name in names}
        pool = set().union(*(set(v) for v in tops.values()))
        sizes.append(len(pool))
        qrels = query["qrels"]
        judged.append(sum(1 for d in pool if qrels.get(d, 0) >= 1)
                      / len(pool) if pool else 0.0)
        for grade, sink in ((1, recall1), (2, recall2)):
            relevant = {d for d, g in qrels.items() if g >= grade}
            sink.append(len(pool & relevant) / len(relevant)
                        if relevant else 0.0)
        for name, ids in tops.items():
            others = set().union(*(
                set(v) for k, v in tops.items() if k != name)) \
                if len(names) > 1 else set()
            unique[name] += len(set(ids) - others)
    return {"depth": depth,
            "mean_pool_size": round(statistics.mean(sizes), 2),
            "empty_pools": sum(s == 0 for s in sizes),
            "judged_positive_share": round(
                statistics.mean(judged), 4),
            "pool_recall_grade1": round(statistics.mean(recall1), 4),
            "pool_recall_grade2": round(statistics.mean(recall2), 4),
            "unique_contributions": {k: v for k, v in unique.items()
                                     if v}}


def zero_diagnosis(index: AlternativeIndex,
                   queries: list[dict]) -> dict:
    """Why AND returns empty: OOV term vs no co-occurrence."""
    causes: collections.Counter = collections.Counter()
    empty = 0
    for query in queries:
        terms = index.query_terms(query["query"])
        if index.candidates(terms, "and"):
            continue
        empty += 1
        if any(not index.postings.get(t) for t in terms):
            causes["has_oov_token"] += 1
        elif index.candidates(terms, "partial_n-1"):
            causes["no_cooccurrence_partial_n-1_fixes"] += 1
        else:
            causes["no_cooccurrence_partial_n-1_empty"] += 1
    return {"empty_and_queries": empty, "causes": dict(causes)}


def dedup_collapsed_metrics(entries: list[dict],
                            ranked: list[list[str]],
                            queries: list[dict]) -> dict:
    """Collapse identical token-multiset docs to a representative,
    remapping qrels by max grade; sensitivity check only."""
    representative: dict[str, str] = {}
    by_signature: dict[tuple, str] = {}
    for entry in entries:
        signature = tuple(sorted(collections.Counter(
            tokens(f"{entry.get('title') or ''} "
                   f"{entry.get('body') or ''}")).items()))
        doc_id = str(entry["id"])
        representative[doc_id] = by_signature.setdefault(
            signature, doc_id)
    collapsed, remapped = [], []
    for ids, query in zip(ranked, queries):
        seen: list[str] = []
        for doc_id in ids:
            rep = representative[doc_id]
            if rep not in seen:
                seen.append(rep)
        collapsed.append(seen)
        merged: dict[str, int] = {}
        for doc_id, grade in query["qrels"].items():
            rep = representative[doc_id]
            merged[rep] = max(grade, merged.get(rep, 0))
        remapped.append({"query": query["query"], "qrels": merged})
    metrics = _per_query_metrics(collapsed, remapped)
    return {"documents": len(entries),
            "unique_signatures": len(by_signature),
            **{k: metrics[k] for k in
               ("ndcg10", "mrr_grade2", "top1_grade2",
                "zero_queries")}}


def evaluate_variants(entries: list[dict], queries: list[dict],
                      *, variants: dict | None = None,
                      baselines: tuple[str, ...] = (
                          "and_current", "and_bm25"),
                      resamples: int = 10000) -> dict[str, Any]:
    """Measure every variant; promotes nothing.

    Returns per-variant metrics, median latency/candidate size,
    paired bootstrap deltas against each baseline, pooling over
    all variants, the AND zero diagnosis and dedup sensitivity
    for the baselines plus or_bm25 when present.
    """
    chosen = VARIANTS if variants is None else variants
    indexes: dict[tuple, AlternativeIndex] = {}

    def index_for(spec: dict) -> AlternativeIndex:
        key = (spec.get("title_weight", 10),
               spec.get("index_transform"))
        if key not in indexes:
            indexes[key] = AlternativeIndex(
                entries, title_weight=key[0],
                transform=stem_lite if key[1] == "stem" else None)
        return indexes[key]

    results: dict[str, Any] = {}
    ranked_by_variant: dict[str, list[list[str]]] = {}
    for name, spec in chosen.items():
        index = index_for(spec)
        search_kwargs = {k: v for k, v in spec.items()
                         if k not in ("title_weight",
                                      "index_transform")}
        ranked, latencies, candidate_sizes = [], [], []
        for query in queries:
            start = time.perf_counter()
            ranked.append(index.search(query["query"],
                                       **search_kwargs))
            latencies.append((time.perf_counter() - start) * 1000)
            terms = index.query_terms(
                query["query"],
                stopwords=bool(spec.get("stopwords")),
                stem=bool(spec.get("stem")),
                dedup=bool(spec.get("dedup_terms", True)))
            candidate_sizes.append(
                len(index.candidates(terms, spec["mode"])))
        ranked_by_variant[name] = ranked
        results[name] = {
            **_per_query_metrics(ranked, queries),
            "median_latency_ms": round(
                statistics.median(latencies), 3),
            "median_candidates": statistics.median(candidate_sizes),
        }
    paired: dict[str, Any] = {}
    for baseline in baselines:
        if baseline not in results:
            continue
        paired[baseline] = {
            name: paired_bootstrap(
                row["ndcg10_per_query"],
                results[baseline]["ndcg10_per_query"],
                resamples=resamples)
            for name, row in results.items()}
    dedup = {name: dedup_collapsed_metrics(
        entries, ranked_by_variant[name], queries)
        for name in (*baselines, "or_bm25")
        if name in ranked_by_variant}
    for row in results.values():
        row.pop("ndcg10_per_query")
        row.pop("rr_per_query")
    return {"documents": len(entries), "queries": len(queries),
            "variants": results, "paired_vs": paired,
            "pooling_all_variants_top10": pooling(
                ranked_by_variant, queries),
            "zero_diagnosis": zero_diagnosis(
                index_for({}), queries),
            "dedup_sensitivity": dedup,
            "promotion_decision": "maintainer (not automatic)"}
