"""Pre-registered synthetic percent-equivalence fixture.

NEW synthetic data, generated deterministically here; the
spent NFCorpus/FiQA/ArguAna/SQuAD sets are not touched.
Gate frozen BEFORE first execution
(docs/PERCENT_EQUIVALENCE.md): word_query/symbol_query/
spelled_query target Recall@10 delta >= +0.50 vs relaxed
baseline, one-sided paired sign test p < 0.01 per arm, no
baseline-only case, correct/nonsense/guard identical,
rescue p95 < 80 ms/query.  Synthetic evidence only
measures the mechanism; promotion needs a real consenting
corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.percent_equivalence import search_percent_equivalence

# (value, PT-BR word form) for 5..100 step 5, hardcoded so
# the fixture does not borrow the module's own table.
_VALUES = (
    (5, "cinco"), (10, "dez"), (15, "quinze"), (20, "vinte"),
    (25, "vinte e cinco"), (30, "trinta"),
    (35, "trinta e cinco"), (40, "quarenta"),
    (45, "quarenta e cinco"), (50, "cinquenta"),
    (55, "cinquenta e cinco"), (60, "sessenta"),
    (65, "sessenta e cinco"), (70, "setenta"),
    (75, "setenta e cinco"), (80, "oitenta"),
    (85, "oitenta e cinco"), (90, "noventa"),
    (95, "noventa e cinco"), (100, "cem"),
)


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for ctx in ("desconto", "juros", "taxa"):
        for i in range(30):
            index.register("syn", f"repeater-{ctx}-{i}",
                           title=f"{ctx} {ctx} {ctx}",
                           body=f"{ctx} contexto geral")
    arms: dict[str, list] = {"word_query": [],
                             "symbol_query": [],
                             "spelled_query": [],
                             "correct": []}
    for i, (value, word) in enumerate(_VALUES):
        index.register("syn", f"word-{i}",
                       title=f"{value}% desconto",
                       body=f"desconto registro detalhe{i}")
        arms["word_query"].append(
            (f"{word} por cento desconto", f"word-{i}"))
        arms["correct"].append(
            (f"{value}% desconto", f"word-{i}"))
        index.register("syn", f"symbol-{i}",
                       title=f"{word} por cento juros",
                       body=f"juros registro detalhe{i}")
        arms["symbol_query"].append(
            (f"{value}% juros", f"symbol-{i}"))
        index.register("syn", f"spelled-{i}",
                       title=f"{value}% taxa",
                       body=f"taxa registro detalhe{i}")
        arms["spelled_query"].append(
            (f"{value} por cento taxa", f"spelled-{i}"))
    arms["nonsense"] = [(f"9{i:02d}% desconto", None)
                        for i in range(20)]
    arms["guard"] = (
        [(f"0{v} por cento desconto", None)
         for v, _w in _VALUES[:4]]
        + [("2,5 por cento desconto", None),
           ("2,5% desconto", None),
           ("0,5% juros", None),
           ("1.5% taxa", None),
           ("por cento desconto", None),
           ("porcento desconto", None),
           ("metade desconto", None),
           ("050% desconto", None)])
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_percent_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("percent_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["percent_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("word_query", "symbol_query", "spelled_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_percent_equivalence(index, query,
                                              limit=10)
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
    out["gate_pass"] = all(
        out[f"{arm}_delta"] >= 0.50
        and out[f"{arm}_sign_test_p_one_sided"] < 0.01
        and out[f"{arm}_only_baseline"] == 0
        for arm in ("word_query", "symbol_query",
                    "spelled_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
