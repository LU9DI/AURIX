"""Pre-registered synthetic calendar-period fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/CALENDAR_PERIOD_EQUIVALENCE.md): semestre/meses/
quinzena arms Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Shared context + repeaters matching context
and every period word make partial match unable to identify
targets.  Synthetic only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.calendar_period_equivalence import (
    search_calendar_period_equivalence)
from aurix.content_index import ContentIndex

_PERIOD_WORDS = ("mes meses bimestre bimestres trimestre "
                 "trimestres semestre semestres ano anos "
                 "decada decadas seculo seculos dia dias "
                 "quinzena quinzenas um uma")


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for context in ("curso", "oficina", "ferias"):
        for i in range(30):
            index.register(
                "syn", f"repeater-{context}-{i}",
                title=f"{context} {context} {context}",
                body=f"{context} {_PERIOD_WORDS} contexto geral")
    arms: dict[str, list] = {"semestre_query": [],
                             "meses_query": [],
                             "quinzena_query": [],
                             "correct": []}
    for i in range(20):
        n = 2 + i
        index.register("syn", f"curso-{i}",
                       title=f"{6 * n} meses curso",
                       body=f"curso registro detalhe{i}")
        arms["semestre_query"].append(
            (f"{n} semestres curso", f"curso-{i}"))
        arms["correct"].append(
            (f"{6 * n} meses curso", f"curso-{i}"))
        n = 22 + i
        index.register("syn", f"oficina-{i}",
                       title=f"{n} semestres oficina",
                       body=f"oficina registro detalhe{i}")
        arms["meses_query"].append(
            (f"{6 * n} meses oficina", f"oficina-{i}"))
        n = 2 + i
        index.register("syn", f"ferias-{i}",
                       title=f"{n} quinzenas ferias",
                       body=f"ferias registro detalhe{i}")
        arms["quinzena_query"].append(
            (f"{15 * n} dias ferias", f"ferias-{i}"))
    arms["nonsense"] = [
        (f"{900 + i} semestres curso", None) for i in range(10)]
    arms["guard"] = [(q, None) for q in (
        "semestre curso",
        "meio semestre curso",
        "decada de 80 curso",
        "seculo xxi curso",
        "1,5 semestre curso",
        "06 meses curso",
        "0 meses curso",
        "menos 1 semestre curso",
        "uma semestre curso",
        "11 seculos curso",
        "ano novo curso",
        "bom dia curso")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_calendar_period_equivalence(index, query,
                                              limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("calendar_period_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["calendar_period_equivalence"] is False for h in hits)


_ARMS = ("semestre_query", "meses_query", "quinzena_query")


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in _ARMS:
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_calendar_period_equivalence(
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
