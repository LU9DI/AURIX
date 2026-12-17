"""Pre-registered synthetic typo-rescue fixture (2026-12-16).

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  60 topics, each with
one target document whose key term is unique to it, plus filler
documents.  Three arms over the same index:

- 40 typo queries: the key term with one character substituted
  (all-OOV, so the relaxed baseline is empty by construction);
- 20 correct queries: the key term verbatim (no-regression arm --
  results must be identical to the baseline, uncorrected);
- 20 nonsense queries: terms far from every vocabulary term
  (harm arm -- must stay empty, no invented relevance).

Gate frozen BEFORE first execution (docs/TYPO_CORRECTION.md):
typo-arm target Recall@10 delta >= +0.50 over the relaxed
baseline, one-sided paired sign test p < 0.01, correct arm
identical 20/20, nonsense arm rescued 0/20, p95 latency
< 80 ms/query on this fixture.  Synthetic evidence only measures
the mechanism; promotion needs a real consenting corpus and
Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.typo_search import search_typo_corrected

N_TOPICS = 60
N_TYPO = 40
N_CORRECT = 20
N_NONSENSE = 20
_GENERIC = "contexto geral registro arquivo nota processo"


def _key(i: int) -> str:
    return f"assunto{i}tema"


def _typo(term: str) -> str:
    # One substitution early in the term: distance 1 to the key,
    # >= 2 to every other topic key (they differ in the digits).
    return term[:3] + "z" + term[4:]


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"{_GENERIC} item{i}")
    for i in range(N_TOPICS):
        index.register("syn", f"target-{i}",
                       title=f"{_key(i)} resumo{i}",
                       body=f"{_key(i)} detalhe{i} {_GENERIC}")
    arms = {
        "typo": [(_typo(_key(i)), f"target-{i}")
                 for i in range(N_TYPO)],
        "correct": [(_key(i), f"target-{i}")
                    for i in range(N_TYPO, N_TYPO + N_CORRECT)],
        "nonsense": [(f"zxqw{i}vbnm", None)
                     for i in range(N_NONSENSE)],
    }
    return index, arms


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    base_ok = typo_ok = only_typo = only_base = 0
    latencies_ms = []
    for query, target in arms["typo"]:
        base = index.search(query, limit=10)
        start = time.perf_counter()
        hits = search_typo_corrected(index, query, limit=10)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        b = target in {h["id"] for h in base}
        m = target in {h["id"] for h in hits}
        base_ok += b
        typo_ok += m
        only_typo += m and not b
        only_base += b and not m
    correct_identical = 0
    for query, _target in arms["correct"]:
        base = index.search(query, limit=10)
        hits = search_typo_corrected(index, query, limit=10)
        stripped = [{k: v for k, v in h.items()
                     if k not in ("typo_corrected", "corrections")}
                    for h in hits]
        if stripped == base and all(
                not h["typo_corrected"] for h in hits):
            correct_identical += 1
    nonsense_rescued = sum(
        bool(search_typo_corrected(index, query, limit=10))
        for query, _target in arms["nonsense"])
    discordant = only_typo + only_base
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_typo, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)]
    return {
        "n_typo": len(arms["typo"]),
        "baseline_typo_recall_at_10": base_ok / len(arms["typo"]),
        "corrected_typo_recall_at_10": typo_ok / len(arms["typo"]),
        "delta": (typo_ok - base_ok) / len(arms["typo"]),
        "only_corrected": only_typo,
        "only_baseline": only_base,
        "sign_test_p_one_sided": p_value,
        "correct_identical": correct_identical,
        "n_correct": len(arms["correct"]),
        "nonsense_rescued": nonsense_rescued,
        "n_nonsense": len(arms["nonsense"]),
        "corrected_p95_ms": p95,
    }
