"""Pre-registered synthetic blood-pressure fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/BLOOD_PRESSURE_EQUIVALENCE.md): colloquial/full/word
arms Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Repeaters share context + pressao/por/mmhg
(title-boosted) so partial match cannot identify targets.
Synthetic only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.blood_pressure_equivalence import (
    _WORDS, search_blood_pressure_equivalence)
from aurix.content_index import ContentIndex


def _pairs() -> list[tuple[int, int]]:
    return ([(9 + i, 6) for i in range(10)]
            + [(9 + i, 8) for i in range(10)])


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for context in ("exame", "consulta", "retorno"):
        for i in range(30):
            index.register(
                "syn", f"repeater-{context}-{i}",
                title=f"{context} {context} {context}",
                body=f"{context} pressao arterial por mmhg "
                     f"hipertensao contexto geral")
    arms: dict[str, list] = {"colloquial_query": [],
                             "full_query": [],
                             "word_query": [],
                             "correct": []}
    for i, (s, d) in enumerate(_pairs()):
        index.register("syn", f"exame-{i}",
                       title=f"{s * 10}/{d * 10} mmhg pressao",
                       body=f"pressao exame registro detalhe{i}")
        arms["colloquial_query"].append(
            (f"pressao {s} por {d} exame", f"exame-{i}"))
        arms["correct"].append(
            (f"pressao {s * 10}/{d * 10} exame", f"exame-{i}"))
        index.register("syn", f"consulta-{i}",
                       title=f"{s} por {d} pressao",
                       body=f"pressao consulta registro detalhe{i}")
        arms["full_query"].append(
            (f"pressao {s * 10}/{d * 10} consulta",
             f"consulta-{i}"))
        index.register("syn", f"retorno-{i}",
                       title=f"{s * 10} {d * 10} mmhg pressao",
                       body=f"pressao retorno registro detalhe{i}")
        arms["word_query"].append(
            (f"pressao {_WORDS[s]} por {_WORDS[d]} retorno",
             f"retorno-{i}"))
    arms["nonsense"] = [
        (f"pressao {19 + i} por 13 exame", None)
        for i in range(10)]
    arms["guard"] = [(q, None) for q in (
        "12 por 8 exame",
        "pressao 8 por 12 exame",
        "pressao 120 por 8 exame",
        "pressao 35 por 20 exame",
        "pressao 12 por 8 por 6 exame",
        "pressao 120/80/60 exame",
        "pressao 12,5 por 8 exame",
        "pressao 012 por 08 exame",
        "pressao 0 por 0 exame",
        "pressao -12 por 8 exame",
        "pressao 12 por 8 e 14 por 9 exame",
        "pressao arterial normal exame")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_blood_pressure_equivalence(index, query,
                                             limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("blood_pressure_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["blood_pressure_equivalence"] is False for h in hits)


_ARMS = ("colloquial_query", "full_query", "word_query")


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in _ARMS:
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_blood_pressure_equivalence(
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
