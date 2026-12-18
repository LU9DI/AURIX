"""Pre-registered synthetic currency-equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/CURRENCY_EQUIVALENCE.md): formatted/word/scale arms
Recall@10 delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Synthetic only; promotion = real consenting corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.currency_equivalence import search_currency_equivalence

# (reais, formatted literal, scale literal), hardcoded so
# the fixture does not borrow the module's own table.
_AMOUNTS = (
    (1500, "R$ 1.500,00", "1,5 mil reais"),
    (2500, "R$ 2.500,00", "2,5 mil reais"),
    (3000, "R$ 3.000,00", "3 mil reais"),
    (4500, "R$ 4.500,00", "4,5 mil reais"),
    (5000, "R$ 5.000,00", "5 mil reais"),
    (7500, "R$ 7.500,00", "7,5 mil reais"),
    (10000, "R$ 10.000,00", "10 mil reais"),
    (12500, "R$ 12.500,00", "12,5 mil reais"),
    (20000, "R$ 20.000,00", "20 mil reais"),
    (35000, "R$ 35.000,00", "35 mil reais"),
    (50000, "R$ 50.000,00", "50 mil reais"),
    (100000, "R$ 100.000,00", "100 mil reais"),
    (250000, "R$ 250.000,00", "250 mil reais"),
    (1000000, "R$ 1.000.000,00", "1 milhoes reais"),
    (1200, "R$ 1.200,00", "1,2 mil reais"),
    (1800, "R$ 1.800,00", "1,8 mil reais"),
    (2200, "R$ 2.200,00", "2,2 mil reais"),
    (6800, "R$ 6.800,00", "6,8 mil reais"),
    (9900, "R$ 9.900,00", "9,9 mil reais"),
    (15000, "R$ 15.000,00", "15 mil reais"),
)


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for ctx in ("multa", "taxa", "aluguel"):
        for i in range(30):
            index.register("syn", f"repeater-{ctx}-{i}",
                           title=f"{ctx} {ctx} {ctx}",
                           body=f"{ctx} contexto geral")
    arms: dict[str, list] = {"formatted_query": [],
                             "word_query": [],
                             "scale_query": [], "correct": []}
    for i, (reais, formatted, scale) in enumerate(_AMOUNTS):
        index.register("syn", f"word-{i}",
                       title=f"{reais} reais multa",
                       body=f"multa registro detalhe{i}")
        arms["formatted_query"].append(
            (f"{formatted} multa", f"word-{i}"))
        arms["correct"].append(
            (f"{reais} reais multa", f"word-{i}"))
        index.register("syn", f"formatted-{i}",
                       title=f"{formatted} taxa",
                       body=f"taxa registro detalhe{i}")
        arms["word_query"].append(
            (f"{reais} reais taxa", f"formatted-{i}"))
        index.register("syn", f"scale-{i}",
                       title=f"{formatted} aluguel",
                       body=f"aluguel registro detalhe{i}")
        arms["scale_query"].append(
            (f"{scale} aluguel", f"scale-{i}"))
    arms["nonsense"] = [
        (f"R$ {v}.000,00 multa", None)
        for v in (7, 8, 9, 11, 13, 14, 16, 17, 18, 19)]
    arms["guard"] = [(q, None) for q in (
        "US$ 100 multa", "$ 100 multa", "100 dolares multa",
        "100 euros multa", "-50 reais multa", "50% multa",
        "1,500 reais multa", "R$ 1.50,00 multa",
        "01.500,00 reais multa", "tempo real multa",
        "R$ 0,00 multa", "1,5 reais multa")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_currency_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("currency_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["currency_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("formatted_query", "word_query", "scale_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_currency_equivalence(index, query,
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
        for arm in ("formatted_query", "word_query",
                    "scale_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
