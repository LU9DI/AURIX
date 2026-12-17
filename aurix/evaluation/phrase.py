"""Pre-registered synthetic phrase-rerank fixture (2026-12-17).

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 phrase queries,
each with one target containing the exact phrase once and 12
distractors repeating both terms scattered (higher baseline
score, so the target sits outside the baseline top-10 by
construction but inside the rerank pool).  Control arms: 20
single-term queries and 20 multi-term queries with no phrase
match anywhere -- both must return the baseline order identical.

Gate frozen BEFORE first execution (docs/PHRASE_RERANK.md):
phrase-arm target Recall@10 delta >= +0.50 over the relaxed
baseline, one-sided paired sign test p < 0.01 with zero
baseline-only cases, control and no-phrase arms identical
20/20, p95 latency < 80 ms/query on this fixture.  Synthetic
evidence only measures the mechanism; promotion needs a real
consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.phrase_search import search_phrase_reranked

N_PHRASE = 40
N_CONTROL = 20
N_NO_PHRASE = 20
N_DISTRACTORS = 12
_GENERIC = "contexto geral registro arquivo nota processo"


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"{_GENERIC} item{i}")
    for i in range(N_PHRASE):
        a, b = f"tema{i}", f"nucleo{i}"
        index.register("syn", f"target-{i}", title=f"resumo{i}",
                       body=f"{a} {b} detalhe{i} {_GENERIC}")
        for j in range(N_DISTRACTORS):
            scattered = " ".join(
                f"{a} {_GENERIC} {b} {_GENERIC}"
                for _ in range(4))
            index.register("syn", f"distractor-{i}-{j}",
                           title=f"nota{i}x{j}", body=scattered)
    for i in range(N_NO_PHRASE):
        a, b = f"solto{i}", f"avulso{i}"
        index.register("syn", f"loose-{i}", title=f"aviso{i}",
                       body=f"{a} {_GENERIC} {b} {_GENERIC}")
    arms = {
        "phrase": [(f"tema{i} nucleo{i}", f"target-{i}")
                   for i in range(N_PHRASE)],
        "control": [(f"tema{i}", None) for i in range(N_CONTROL)],
        "no_phrase": [(f"solto{i} avulso{i}", None)
                      for i in range(N_NO_PHRASE)],
    }
    return index, arms


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_phrase_reranked(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("phrase_match", "phrase_count_title",
                              "phrase_count_body", "baseline_rank")}
                for h in hits]
    return stripped == base


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    base_ok = phrase_ok = only_phrase = only_base = 0
    latencies_ms = []
    for query, target in arms["phrase"]:
        base = index.search(query, limit=10)
        start = time.perf_counter()
        hits = search_phrase_reranked(index, query, limit=10)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        b = target in {h["id"] for h in base}
        m = target in {h["id"] for h in hits}
        base_ok += b
        phrase_ok += m
        only_phrase += m and not b
        only_base += b and not m
    control_identical = sum(_identical(index, q)
                            for q, _ in arms["control"])
    no_phrase_identical = sum(_identical(index, q)
                              for q, _ in arms["no_phrase"])
    discordant = only_phrase + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_phrase, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_phrase": len(arms["phrase"]),
        "baseline_recall_at_10": base_ok / len(arms["phrase"]),
        "phrase_recall_at_10": phrase_ok / len(arms["phrase"]),
        "delta": (phrase_ok - base_ok) / len(arms["phrase"]),
        "only_phrase": only_phrase,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "control_identical": control_identical,
        "n_control": len(arms["control"]),
        "no_phrase_identical": no_phrase_identical,
        "n_no_phrase": len(arms["no_phrase"]),
        "phrase_p95_ms": p95,
    }
