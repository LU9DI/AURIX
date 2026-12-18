"""Pre-registered synthetic temperature equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/TEMPERATURE_EQUIVALENCE.md): fahrenheit/celsius/
kelvin arms Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Shared context + repeaters matching context
and scale words make partial match unable to identify
targets.  Synthetic only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.temperature_equivalence import (
    search_temperature_equivalence)


def _fahrenheit(celsius: int) -> int:
    # Fixture Celsius values are multiples of 5: exact int.
    return celsius * 9 // 5 + 32


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for context in ("forno", "estufa", "laboratorio"):
        for i in range(30):
            index.register(
                "syn", f"repeater-{context}-{i}",
                title=f"{context} {context} {context}",
                body=(f"{context} graus celsius fahrenheit "
                      "kelvin c f k contexto geral"))
    arms: dict[str, list] = {"fahrenheit_query": [],
                             "celsius_query": [],
                             "kelvin_query": [],
                             "correct": []}
    for i in range(20):
        celsius = 20 + 5 * i
        index.register(
            "syn", f"forno-{i}",
            title=f"{celsius} °C forno",
            body=f"forno registro detalhe{i}")
        arms["fahrenheit_query"].append(
            (f"{_fahrenheit(celsius)} °F forno", f"forno-{i}"))
        arms["correct"].append(
            (f"{celsius} °C forno", f"forno-{i}"))
        celsius = 120 + 5 * i
        index.register(
            "syn", f"estufa-{i}",
            title=f"{_fahrenheit(celsius)} °F estufa",
            body=f"estufa registro detalhe{i}")
        arms["celsius_query"].append(
            (f"{celsius} graus celsius estufa",
             f"estufa-{i}"))
        celsius = 5 * i
        index.register(
            "syn", f"lab-{i}",
            title=f"{celsius} °C laboratorio",
            body=f"laboratorio registro detalhe{i}")
        arms["kelvin_query"].append(
            (f"{273 + celsius},15 kelvin laboratorio",
             f"lab-{i}"))
    arms["nonsense"] = [
        (f"{500 + 9 * i} °F forno", None) for i in range(10)]
    arms["guard"] = [(q, None) for q in (
        "25 graus forno",
        "298 graus kelvin laboratorio",
        "298 k laboratorio",
        "-300 °C forno",
        "025 °C forno",
        "1.000 °C forno",
        "25,555 °C forno",
        "-0 °C forno",
        "20000 °C forno",
        "celsius forno",
        "25 graus celsius angulo",
        "40 graus celsius alcool")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_temperature_equivalence(index, query,
                                          limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("temperature_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["temperature_equivalence"] is False for h in hits)


_ARMS = ("fahrenheit_query", "celsius_query", "kelvin_query")


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in _ARMS:
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_temperature_equivalence(
                index, query, limit=10)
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
        for arm in _ARMS) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
