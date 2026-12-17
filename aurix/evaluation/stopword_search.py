"""Pre-registered synthetic stopword-rescue fixture.

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 natural queries
(3 content terms + stopwords absent from every document): 12
distractors repeat one content term (high OR score) and outscore
5 targets holding all 3 content terms once, because the stopwords
empty the AND and the relaxed fallback degrades to OR.  20
no-stopword controls and 20 no-rescue controls must be identical
to the baseline.

Gate frozen BEFORE first execution (docs/STOPWORD_RESCUE.md):
mean Recall@10 of the 5 targets delta >= +0.40 over the baseline,
one-sided paired sign test p < 0.01 with zero baseline-only cases
(success = >=3 of 5 targets in top-10), both control arms
identical 20/20, p95 latency < 80 ms/query.  Synthetic evidence
only measures the mechanism; promotion needs a real consenting
corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.stopword_search import search_stopwords

N_QUERIES = 40
N_CONTROLS = 20
N_DISTRACTORS = 12
N_TARGETS = 5


def build_fixture() -> tuple[ContentIndex,
                             list[tuple[str, list[str]]],
                             list[str], list[str]]:
    index = ContentIndex()
    for i in range(200):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral registro item{i}")
    arms = []
    for i in range(N_QUERIES):
        a, b, c = f"tema{i}", f"assunto{i}", f"topico{i}"
        for j in range(N_DISTRACTORS):
            index.register(
                "syn", f"repeater-{i}-{j}", title=f"repete{i}x{j}",
                body=" ".join([a] * 20 + [f"ruido{i}x{j}"]))
        targets = []
        for j in range(N_TARGETS):
            index.register(
                "syn", f"target-{i}-{j}", title=f"alvo{i}x{j}",
                body=f"{a} {b} {c} detalhe{i}x{j} registro")
            targets.append(f"target-{i}-{j}")
        arms.append((f"o que e {a} para {b} em {c}", targets))
    plain = [f"tema{i} assunto{i} topico{i}"
             for i in range(N_CONTROLS)]
    no_rescue = [f"o que e para em ausente{i}"
                 for i in range(N_CONTROLS)]
    return index, arms, plain, no_rescue


def evaluate() -> dict[str, Any]:
    index, arms, plain, no_rescue = build_fixture()
    base_recall = rescue_recall = 0.0
    only_rescue = only_base = 0
    latencies_ms = []
    for query, targets in arms:
        base = index.search(query, limit=10)
        start = time.perf_counter()
        rescued = search_stopwords(index, query, limit=10)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        base_hits = len({h["id"] for h in base} & set(targets))
        rescue_hits = len({h["id"] for h in rescued} & set(targets))
        base_recall += base_hits / len(targets)
        rescue_recall += rescue_hits / len(targets)
        only_rescue += rescue_hits >= 3 > base_hits
        only_base += base_hits >= 3 > rescue_hits
    plain_identical = sum(
        [h["id"] for h in search_stopwords(index, q, limit=10)]
        == [h["id"] for h in index.search(q, limit=10)]
        for q in plain)
    no_rescue_identical = sum(
        [h["id"] for h in search_stopwords(index, q, limit=10)]
        == [h["id"] for h in index.search(q, limit=10)]
        for q in no_rescue)
    n = len(arms)
    discordant = only_rescue + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_rescue, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_queries": n,
        "n_controls": N_CONTROLS,
        "baseline_target_recall_at_10": base_recall / n,
        "rescue_target_recall_at_10": rescue_recall / n,
        "delta": (rescue_recall - base_recall) / n,
        "only_rescue": only_rescue,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "plain_identical": plain_identical,
        "no_rescue_identical": no_rescue_identical,
        "rescue_p95_ms": p95,
    }
