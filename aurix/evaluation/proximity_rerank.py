"""Pre-registered synthetic proximity-rerank fixture.

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 queries (3 terms
each): 12 scattered documents repeat the query terms far apart
(span >> window, high score) and outscore 5 close targets whose
terms sit within span 5 but reordered with intervening tokens, so
exact-phrase rerank (#165) cannot promote them.  20 control queries
have only scattered documents, so the rerank must be a no-op there.

Gate frozen BEFORE first execution (docs/PROXIMITY_RERANK.md):
mean Recall@10 of the 5 targets delta >= +0.40 over the baseline,
one-sided paired sign test p < 0.01 with zero baseline-only cases
(success = >=3 of 5 targets in top-10), window=2 identical to
baseline 40/40, scattered controls identical 20/20, p95 latency
< 80 ms/query.  Synthetic evidence only measures the mechanism;
promotion needs a real consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.proximity_rerank import search_proximity

N_QUERIES = 40
N_CONTROLS = 20
N_SCATTERED = 12
N_TARGETS = 5
WINDOW = 8


def _scattered(index: ContentIndex, i: int, j: int,
               terms: tuple[str, str, str]) -> None:
    a, b, c = terms
    filler = " ".join(f"longe{i}x{j}x{k}" for k in range(15))
    body = " ".join([a, filler, b, filler, c, filler,
                     a, filler, b, filler, c])
    index.register("syn", f"scattered-{i}-{j}",
                   title=f"espalhado{i}x{j}", body=body)


def build_fixture() -> tuple[ContentIndex,
                             list[tuple[str, list[str]]],
                             list[str]]:
    index = ContentIndex()
    for i in range(200):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral registro item{i}")
    arms = []
    for i in range(N_QUERIES):
        terms = (f"tema{i}", f"assunto{i}", f"topico{i}")
        a, b, c = terms
        for j in range(N_SCATTERED):
            _scattered(index, i, j, terms)
        targets = []
        for j in range(N_TARGETS):
            index.register(
                "syn", f"close-{i}-{j}", title=f"perto{i}x{j}",
                body=f"{c} meio{i}x{j} {a} junto{i}x{j} {b} "
                     f"detalhe{i}x{j} registro")
            targets.append(f"close-{i}-{j}")
        arms.append((f"{a} {b} {c}", targets))
    controls = []
    for i in range(N_CONTROLS):
        terms = (f"controle{i}", f"materia{i}", f"assuntoctl{i}")
        for j in range(N_SCATTERED):
            _scattered(index, 1000 + i, j, terms)
        controls.append(" ".join(terms))
    return index, arms, controls


def evaluate() -> dict[str, Any]:
    index, arms, controls = build_fixture()
    base_recall = prox_recall = 0.0
    only_prox = only_base = 0
    window2_identical = 0
    latencies_ms = []
    for query, targets in arms:
        base = index.search(query, limit=10)
        start = time.perf_counter()
        prox = search_proximity(index, query, limit=10, pool=50,
                                window=WINDOW)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        base_hits = len({h["id"] for h in base} & set(targets))
        prox_hits = len({h["id"] for h in prox} & set(targets))
        base_recall += base_hits / len(targets)
        prox_recall += prox_hits / len(targets)
        only_prox += prox_hits >= 3 > base_hits
        only_base += base_hits >= 3 > prox_hits
        narrow = search_proximity(index, query, limit=10, pool=50,
                                  window=2)
        window2_identical += (
            [h["id"] for h in narrow] == [h["id"] for h in base])
    control_identical = 0
    for query in controls:
        base = index.search(query, limit=10)
        prox = search_proximity(index, query, limit=10, pool=50,
                                window=WINDOW)
        control_identical += (
            [h["id"] for h in prox] == [h["id"] for h in base])
    n = len(arms)
    discordant = only_prox + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_prox, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_queries": n,
        "n_controls": len(controls),
        "baseline_target_recall_at_10": base_recall / n,
        "proximity_target_recall_at_10": prox_recall / n,
        "delta": (prox_recall - base_recall) / n,
        "only_proximity": only_prox,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "window2_identical": window2_identical,
        "control_identical": control_identical,
        "proximity_p95_ms": p95,
    }
