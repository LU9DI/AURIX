"""Pre-registered synthetic clock-time equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/CLOCK_TIME_EQUIVALENCE.md): colon/word/period arms
Recall@10 delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Synthetic only; promotion = real consenting corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.clock_time_equivalence import (
    search_clock_time_equivalence)
from aurix.content_index import ContentIndex

# (hour24, minute), hardcoded so the fixture does not
# borrow the module's own table.
_TIMES = (
    (13, 15), (14, 30), (15, 45), (16, 20), (17, 10),
    (18, 40), (19, 25), (20, 50), (21, 5), (22, 35),
    (13, 55), (14, 5), (15, 15), (16, 45), (17, 30),
    (18, 15), (19, 45), (20, 20), (21, 40), (22, 10),
)


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for ctx in ("reuniao", "aula", "voo"):
        for i in range(30):
            index.register("syn", f"repeater-{ctx}-{i}",
                           title=f"{ctx} {ctx} {ctx}",
                           body=f"{ctx} contexto geral")
    arms: dict[str, list] = {"colon_query": [],
                             "word_query": [],
                             "period_query": [], "correct": []}
    for i, (h, m) in enumerate(_TIMES):
        index.register("syn", f"compact-{i}",
                       title=f"{h}h{m:02d} reuniao",
                       body=f"reuniao registro detalhe{i}")
        arms["colon_query"].append(
            (f"{h}:{m:02d} reuniao", f"compact-{i}"))
        arms["correct"].append(
            (f"{h}h{m:02d} reuniao", f"compact-{i}"))
        index.register("syn", f"word-{i}",
                       title=f"{h}h{m:02d} aula",
                       body=f"aula registro detalhe{i}")
        arms["word_query"].append(
            (f"{h} horas e {m} minutos aula", f"word-{i}"))
        index.register("syn", f"period-{i}",
                       title=f"{h}h{m:02d} voo",
                       body=f"voo registro detalhe{i}")
        period = "tarde" if h <= 17 else "noite"
        arms["period_query"].append(
            (f"{h - 12}h{m:02d} da {period} voo",
             f"period-{i}"))
    arms["nonsense"] = [
        (f"23h{m:02d} reuniao", None)
        for m in (1, 7, 13, 19, 23, 29, 37, 43, 53, 59)]
    arms["guard"] = [(q, None) for q in (
        "25h30 reuniao", "14h75 reuniao", "14:30:15 reuniao",
        "2 horas de espera reuniao", "durante 2 horas reuniao",
        "placar 14:30 reuniao", "13h30 da tarde reuniao",
        "12h30 da manha reuniao", "14.30 reuniao",
        "meio dia reuniao", "2 horas reuniao",
        "1h30 da noite reuniao")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_clock_time_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("clock_time_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["clock_time_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("colon_query", "word_query", "period_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_clock_time_equivalence(index, query,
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
        for arm in ("colon_query", "word_query",
                    "period_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
