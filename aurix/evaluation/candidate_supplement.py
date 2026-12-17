"""Pre-registered synthetic candidate-supplement fixture.

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 thin-AND
queries (3 terms each): exactly one document contains all three
terms, so the relaxed baseline returns that single hit and the
target -- matching 2 of 3 terms -- is never a candidate.
Twelve one-term distractors per query repeat a single term with
a higher raw score, so a naive OR supplement would flood the
freed slots; the n-1 quorum must exclude them.  Control arms:
20 full-AND queries (12 AND hits >= min_candidates) and 20
empty-AND queries (relaxed owns them) -- both must return the
baseline identical.

Gate frozen BEFORE first execution
(docs/CANDIDATE_SUPPLEMENT.md): thin-arm target Recall@10 delta
>= +0.50 over the relaxed baseline, one-sided paired sign test
p < 0.01 with zero baseline-only cases, both control arms
identical 20/20, audit flags all 40 thin queries as thin,
p95 latency < 80 ms/query on this fixture.  Synthetic evidence
only measures the mechanism; promotion needs a real consenting
corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.candidate_supplement import (
    candidate_audit, search_supplemented)
from aurix.content_index import ContentIndex

N_THIN = 40
N_FULL = 20
N_EMPTY = 20
N_ONE_TERM = 12
_GENERIC = "contexto geral registro arquivo nota processo"
_ANNOTATIONS = ("candidate_origin", "matched_terms",
                "query_term_count")


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"{_GENERIC} item{i}")
    for i in range(N_THIN):
        a, b, c = f"alfa{i}", f"beta{i}", f"gama{i}"
        index.register("syn", f"and-{i}", title=f"unico{i}",
                       body=f"{a} {b} {c} {_GENERIC}")
        index.register("syn", f"target-{i}", title=f"alvo{i}",
                       body=f"{a} {b} {a} {b} {_GENERIC}")
        for j in range(3):
            index.register("syn", f"pair-{i}-{j}",
                           title=f"par{i}x{j}",
                           body=f"{a} {c} {_GENERIC}")
        for j in range(N_ONE_TERM):
            index.register("syn", f"one-{i}-{j}",
                           title=f"solo{i}x{j}",
                           body=" ".join([a] * 8) + f" {_GENERIC}")
    for i in range(N_FULL):
        a, b, c = f"cheio{i}", f"completo{i}", f"total{i}"
        for j in range(12):
            index.register("syn", f"full-{i}-{j}",
                           title=f"cheio{i}x{j}",
                           body=f"{a} {b} {c} {_GENERIC}")
    for i in range(N_EMPTY):
        a, b, c = f"vazio{i}", f"solto{i}", f"avulso{i}"
        index.register("syn", f"empty-{i}-ab", title=f"v{i}ab",
                       body=f"{a} {b} {_GENERIC}")
        index.register("syn", f"empty-{i}-bc", title=f"v{i}bc",
                       body=f"{b} {c} {_GENERIC}")
        index.register("syn", f"empty-{i}-ac", title=f"v{i}ac",
                       body=f"{a} {c} {_GENERIC}")
    arms = {
        "thin": [(f"alfa{i} beta{i} gama{i}", f"target-{i}")
                 for i in range(N_THIN)],
        "full": [(f"cheio{i} completo{i} total{i}", None)
                 for i in range(N_FULL)],
        "empty": [(f"vazio{i} solto{i} avulso{i}", None)
                  for i in range(N_EMPTY)],
    }
    return index, arms


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_supplemented(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in _ANNOTATIONS} for h in hits]
    return stripped == base


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    base_ok = supp_ok = only_supp = only_base = 0
    thin_flagged = 0
    latencies_ms = []
    for query, target in arms["thin"]:
        base = index.search(query, limit=10)
        start = time.perf_counter()
        hits = search_supplemented(index, query, limit=10)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        thin_flagged += candidate_audit(index, query)["thin_and"]
        b = target in {h["id"] for h in base}
        m = target in {h["id"] for h in hits}
        base_ok += b
        supp_ok += m
        only_supp += m and not b
        only_base += b and not m
    full_identical = sum(_identical(index, q)
                         for q, _ in arms["full"])
    empty_identical = sum(_identical(index, q)
                          for q, _ in arms["empty"])
    discordant = only_supp + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_supp, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_thin": len(arms["thin"]),
        "baseline_recall_at_10": base_ok / len(arms["thin"]),
        "supplemented_recall_at_10": supp_ok / len(arms["thin"]),
        "delta": (supp_ok - base_ok) / len(arms["thin"]),
        "only_supplemented": only_supp,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "thin_flagged_by_audit": thin_flagged,
        "full_identical": full_identical,
        "n_full": len(arms["full"]),
        "empty_identical": empty_identical,
        "n_empty": len(arms["empty"]),
        "supplemented_p95_ms": p95,
    }
