"""Pre-registered synthetic quorum-fallback fixture.

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 queries (3 present
terms + 1 absent term, so AND is empty): 12 distractors repeat one
term (high OR score) and outscore 5 targets holding 2 of the 3
terms once.  20 non-empty-AND controls and 20 empty-quorum
controls must be identical to the baseline.

Gate frozen BEFORE first execution (docs/QUORUM_FALLBACK.md):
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
from aurix.quorum_search import search_quorum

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
                body=f"{a} {b} detalhe{i}x{j} registro")
            targets.append(f"target-{i}-{j}")
        # c is present only in its own singleton doc, so no doc
        # holds a+b+c (AND empty) but targets meet quorum 2.
        index.register("syn", f"singleton-{i}", title=f"solo{i}",
                       body=f"{c} isolado{i}")
        arms.append((f"{a} {b} {c} ausente{i}", targets))
    plain = [f"tema{i} assunto{i}" for i in range(N_CONTROLS)]
    empty_quorum = []
    for i in range(N_CONTROLS):
        x, y, z = f"soloa{i}", f"solob{i}", f"soloc{i}"
        for term in (x, y, z):
            index.register("syn", f"only-{term}", title=term,
                           body=f"{term} unico{term}")
        empty_quorum.append(f"{x} {y} {z} ausenteq{i}")
    return index, arms, plain, empty_quorum


def evaluate() -> dict[str, Any]:
    index, arms, plain, empty_quorum = build_fixture()
    base_recall = quorum_recall = 0.0
    only_quorum = only_base = 0
    latencies_ms = []
    for query, targets in arms:
        base = index.search(query, limit=10)
        start = time.perf_counter()
        rescued = search_quorum(index, query, limit=10)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        base_hits = len({h["id"] for h in base} & set(targets))
        quorum_hits = len({h["id"] for h in rescued} & set(targets))
        base_recall += base_hits / len(targets)
        quorum_recall += quorum_hits / len(targets)
        only_quorum += quorum_hits >= 3 > base_hits
        only_base += base_hits >= 3 > quorum_hits
    plain_identical = sum(
        [h["id"] for h in search_quorum(index, q, limit=10)]
        == [h["id"] for h in index.search(q, limit=10)]
        for q in plain)
    empty_identical = sum(
        [h["id"] for h in search_quorum(index, q, limit=10)]
        == [h["id"] for h in index.search(q, limit=10)]
        for q in empty_quorum)
    n = len(arms)
    discordant = only_quorum + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_quorum, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_queries": n,
        "n_controls": N_CONTROLS,
        "baseline_target_recall_at_10": base_recall / n,
        "quorum_target_recall_at_10": quorum_recall / n,
        "delta": (quorum_recall - base_recall) / n,
        "only_quorum": only_quorum,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "plain_identical": plain_identical,
        "empty_quorum_identical": empty_identical,
        "quorum_p95_ms": p95,
    }
