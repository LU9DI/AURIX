"""Pre-registered synthetic numeric-equivalence fixture.

NEW synthetic data, generated deterministically here; the
spent NFCorpus/FiQA/ArguAna/SQuAD sets are not touched.
Arms over the same index (30 exact-context repeaters per
context bury the target under the relaxed baseline):

- grouped (20): document ``11.000 reais``, query ``11000
  reais`` -- plain value OOV, AND empty;
- scale (20): document ``21 mil creditos``, query ``21000
  creditos``;
- word (20): document ``duas parcelas``, query ``2
  parcelas``;
- correct (20): grouped literal verbatim (no-regression arm
  -- identical to baseline);
- nonsense (20): invented large value + real context (harm
  arm -- identical to baseline, zero rescued);
- guard (10): leading-zero codes + context (identical,
  never transformed).

Gate frozen BEFORE first execution
(docs/NUMERIC_EQUIVALENCE.md): grouped/scale/word target
Recall@10 delta >= +0.50 vs relaxed baseline, one-sided
paired sign test p < 0.01 per arm, no baseline-only case,
correct/nonsense/guard identical, rescue p95 < 80 ms/query.
Synthetic evidence only measures the mechanism; promotion
needs a real consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.numeric_equivalence import search_numeric_equivalence

_WORDS = ((2, "duas"), (3, "tres"), (4, "quatro"), (5, "cinco"),
          (6, "seis"), (7, "sete"), (8, "oito"), (9, "nove"),
          (10, "dez"), (11, "onze"), (12, "doze"), (13, "treze"),
          (14, "quatorze"), (15, "quinze"), (16, "dezesseis"),
          (17, "dezessete"), (18, "dezoito"), (19, "dezenove"),
          (20, "vinte"), (30, "trinta"))


def _grouped(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for ctx in ("reais", "creditos", "parcelas"):
        for i in range(30):
            index.register("syn", f"repeater-{ctx}-{i}",
                           title=f"{ctx} {ctx} {ctx}",
                           body=f"{ctx} contexto geral")
    arms: dict[str, list] = {"grouped": [], "scale": [],
                             "word": [], "correct": []}
    for i in range(20):
        value = (i + 1) * 1000
        index.register("syn", f"grouped-{i}",
                       title=f"{_grouped(value)} reais",
                       body=f"reais registro detalhe{i}")
        arms["grouped"].append((f"{value} reais", f"grouped-{i}"))
        arms["correct"].append(
            (f"{_grouped(value)} reais", f"grouped-{i}"))
        n = 21 + i
        index.register("syn", f"scale-{i}",
                       title=f"{n} mil creditos",
                       body=f"creditos registro detalhe{i}")
        arms["scale"].append((f"{n * 1000} creditos", f"scale-{i}"))
        digit, word = _WORDS[i]
        index.register("syn", f"word-{i}",
                       title=f"{word} parcelas",
                       body=f"parcelas registro detalhe{i}")
        arms["word"].append((f"{digit} parcelas", f"word-{i}"))
    arms["nonsense"] = [(f"98765{i} reais", None)
                        for i in range(20)]
    arms["guard"] = [(f"00{i} reais", None) for i in range(10)]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_numeric_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("numeric_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["numeric_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("grouped", "scale", "word"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_numeric_equivalence(index, query, limit=10)
            latencies_ms.append(
                (time.perf_counter() - start) * 1000)
            b = target in {h["id"] for h in base}
            m = target in {h["id"] for h in hits}
            base_ok += b
            rescue_ok += m
            only_rescue += m and not b
            only_base += b and not m
        n = len(arms[arm])
        out[f"n_{arm}"] = n
        out[f"baseline_{arm}_recall_at_10"] = base_ok / n
        out[f"rescue_{arm}_recall_at_10"] = rescue_ok / n
        out[f"{arm}_delta"] = (rescue_ok - base_ok) / n
        out[f"{arm}_only_rescue"] = only_rescue
        out[f"{arm}_only_baseline"] = only_base
        out[f"{arm}_sign_test_p_one_sided"] = _sign_p(
            only_rescue, only_base)
    for arm in ("correct", "nonsense", "guard"):
        out[f"n_{arm}"] = len(arms[arm])
        out[f"{arm}_identical"] = sum(
            _identical(index, query) for query, _t in arms[arm])
    latencies_ms.sort()
    out["rescue_p95_ms"] = latencies_ms[
        min(len(latencies_ms) - 1,
            int(math.ceil(0.95 * len(latencies_ms))) - 1)]
    return out
