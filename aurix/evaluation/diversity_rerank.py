"""Pre-registered synthetic diversity-rerank fixture.

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 queries (2 terms
each): 12 near-duplicate documents repeat the query terms and
share one body vocabulary (differing by a single token, so exact
fingerprint dedupe cannot collapse them) and outscore 5 distinct
relevant documents that carry the query terms once plus disjoint
vocabularies.  The relaxed baseline top-10 is all near-duplicates;
MMR must spend freed slots on the distinct documents.

Gate frozen BEFORE first execution (docs/DIVERSITY_RERANK.md):
mean Recall@10 of the 5 distinct targets delta >= +0.40 over the
baseline, one-sided paired sign test p < 0.01 with zero
baseline-only cases (success = >=3 of 5 distinct in top-10),
top-1 preserved 40/40, lambda=1 identical to baseline 40/40,
p95 latency < 80 ms/query.  Synthetic evidence only measures the
mechanism; promotion needs a real consenting corpus and Lucas's
decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.diversity_rerank import search_diverse

N_QUERIES = 40
N_DUPS = 12
N_DISTINCT = 5
LAMBDA = 0.5


def build_fixture() -> tuple[ContentIndex, list[tuple[str, list[str]]]]:
    index = ContentIndex()
    for i in range(200):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral registro item{i}")
    arms = []
    for i in range(N_QUERIES):
        a, b = f"tema{i}", f"assunto{i}"
        shared = " ".join(f"comum{i}x{j}" for j in range(20))
        for j in range(N_DUPS):
            index.register(
                "syn", f"dup-{i}-{j}", title=f"copia{i}x{j}",
                body=f"{a} {b} {a} {b} {a} {b} {shared} variante{j}")
        targets = []
        for j in range(N_DISTINCT):
            distinct = " ".join(f"distinto{i}x{j}x{k}"
                                for k in range(15))
            index.register("syn", f"distinct-{i}-{j}",
                           title=f"unico{i}x{j}",
                           body=f"{a} {b} {distinct}")
            targets.append(f"distinct-{i}-{j}")
        arms.append((f"{a} {b}", targets))
    return index, arms


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    base_recall = diverse_recall = 0.0
    only_diverse = only_base = 0
    top1_preserved = lambda1_identical = 0
    latencies_ms = []
    for query, targets in arms:
        base = index.search(query, limit=10)
        start = time.perf_counter()
        diverse = search_diverse(index, query, limit=10, pool=50,
                                 lambda_=LAMBDA)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        base_hits = len({h["id"] for h in base} & set(targets))
        diverse_hits = len({h["id"] for h in diverse}
                           & set(targets))
        base_recall += base_hits / len(targets)
        diverse_recall += diverse_hits / len(targets)
        only_diverse += diverse_hits >= 3 > base_hits
        only_base += base_hits >= 3 > diverse_hits
        top1_preserved += bool(base and diverse
                               and base[0]["id"] == diverse[0]["id"])
        lambda1 = search_diverse(index, query, limit=10, pool=50,
                                 lambda_=1.0)
        lambda1_identical += (
            [h["id"] for h in lambda1] == [h["id"] for h in base])
    n = len(arms)
    discordant = only_diverse + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_diverse, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_queries": n,
        "baseline_distinct_recall_at_10": base_recall / n,
        "diverse_distinct_recall_at_10": diverse_recall / n,
        "delta": (diverse_recall - base_recall) / n,
        "only_diverse": only_diverse,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "top1_preserved": top1_preserved,
        "lambda1_identical": lambda1_identical,
        "diverse_p95_ms": p95,
    }
