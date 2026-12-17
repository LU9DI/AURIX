"""Pre-registered synthetic two-hop fixture (2026-12-16).

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  60 two-hop cases:
support-1 shares terms with the query and names a bridge entity;
support-2 contains the bridge entity and the outcome, sharing
no query term in 40 cases (unreachable in one pass by
construction) and one outcome term in 20 cases (already
complete in one pass -- the no-regression arm).  Each case also
plants drift: 3 documents sharing the topic term and naming a
false bridge, 3 false-bridge targets, and generic filler whose
terms are majority terms the relaxed fallback must drop.

Gate frozen BEFORE first execution (docs/MULTIHOP_EXPANSION.md):
complete-support Recall@10 delta >= +0.08 over the relaxed
single pass, one-sided paired sign test p < 0.01, multihop
p95 latency < 80 ms/query on this fixture.  Synthetic evidence
only measures the mechanism; promotion needs a real consenting
corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.multihop import search_multihop

_GENERIC = "contexto geral registro arquivo nota processo"
N_CASES = 60
N_ALREADY_COMPLETE = 20


def build_fixture() -> tuple[ContentIndex, list[dict[str, Any]]]:
    index = ContentIndex()
    cases = []
    for i in range(N_CASES):
        index.register("syn", f"generic-{i}", title=f"geral{i}",
                       body=_GENERIC)
        for j in range(3):
            index.register(
                "syn", f"drift-{i}-{j}",
                title=f"tema{i} vizinho{i}{j}",
                body=f"tema{i} vizinho{i}{j} pontefalsa{i}{j} "
                     f"{_GENERIC}")
            index.register(
                "syn", f"false-{i}-{j}",
                title=f"pontefalsa{i}{j} destino{i}{j}",
                body=f"pontefalsa{i}{j} destino{i}{j} {_GENERIC}")
        index.register(
            "syn", f"support2-{i}",
            title=f"ponte{i} desfecho{i}",
            body=f"ponte{i} desfecho{i} resultado{i} {_GENERIC}")
        index.register(
            "syn", f"support1-{i}",
            title=f"tema{i} alfa{i}",
            body=f"alfa{i} tema{i} ponte{i} {_GENERIC}")
        query = f"alfa{i} tema{i}"
        if i < N_ALREADY_COMPLETE:
            query += f" desfecho{i}"
        cases.append({"query": query,
                      "support": (f"support1-{i}", f"support2-{i}")})
    return index, cases


def _complete(hits: list[dict[str, Any]],
              support: tuple[str, str]) -> bool:
    ids = {hit["id"] for hit in hits}
    return all(doc in ids for doc in support)


def evaluate() -> dict[str, Any]:
    index, cases = build_fixture()
    base_ok = multi_ok = only_multi = only_base = 0
    latencies_ms = []
    for case in cases:
        base = index.search(case["query"], limit=10)
        start = time.perf_counter()
        multi = search_multihop(index, case["query"], limit=10)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        b, m = _complete(base, case["support"]), \
            _complete(multi, case["support"])
        base_ok += b
        multi_ok += m
        only_multi += m and not b
        only_base += b and not m
    discordant = only_multi + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_multi, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_cases": len(cases),
        "baseline_complete_recall_at_10": base_ok / len(cases),
        "multihop_complete_recall_at_10": multi_ok / len(cases),
        "delta": (multi_ok - base_ok) / len(cases),
        "only_multihop": only_multi,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "multihop_p95_ms": p95,
    }
