"""Pre-registered synthetic plate equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/PLATE_EQUIVALENCE.md): legacy/mercosul/spaced arms
Recall@10 delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Synthetic plates only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.plate_equivalence import search_plate_equivalence


def _plate(i: int, offset: int) -> tuple[str, str]:
    # Hardcoded arithmetic table, not the module's logic:
    # legacy LLLNNNN and its Mercosul LLLNLNN conversion
    # (second digit 0-9 -> A-J), computed here independently.
    letters = "".join(
        chr(ord("b") + (offset + i + k) % 20) for k in range(3))
    d1, d2 = 1 + (i + offset) % 8, (3 * i + offset) % 10
    tail = f"{10 + i:02d}"
    legacy = f"{letters}{d1}{d2}{tail}"
    mercosul = f"{letters}{d1}{chr(ord('a') + d2)}{tail}"
    return legacy, mercosul


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for i in range(30):
        index.register("syn", f"repeater-{i}",
                       title="veiculo veiculo veiculo",
                       body="veiculo contexto geral")
    arms: dict[str, list] = {"legacy_query": [],
                             "mercosul_query": [],
                             "spaced_query": [], "correct": []}
    for i in range(20):
        legacy, mercosul = _plate(i, 0)
        index.register("syn", f"mercosul-{i}",
                       title=f"{mercosul} veiculo",
                       body=f"veiculo registro detalhe{i}")
        arms["legacy_query"].append(
            (f"{legacy[:3]}-{legacy[3:]} veiculo",
             f"mercosul-{i}"))
        arms["correct"].append(
            (f"{mercosul} veiculo", f"mercosul-{i}"))
        legacy, mercosul = _plate(i, 7)
        index.register("syn", f"legacy-{i}",
                       title=f"{legacy[:3]}-{legacy[3:]} veiculo",
                       body=f"veiculo registro detalhe{i}")
        arms["mercosul_query"].append(
            (f"{mercosul} veiculo", f"legacy-{i}"))
        legacy, mercosul = _plate(i, 13)
        index.register("syn", f"concat-{i}",
                       title=f"{mercosul} veiculo",
                       body=f"veiculo registro detalhe{i}")
        arms["spaced_query"].append(
            (f"placa {legacy[:3]} {legacy[3:]} veiculo",
             f"concat-{i}"))
    arms["nonsense"] = [
        (f"zzz{9000 + i} veiculo", None) for i in range(10)]
    arms["guard"] = [(q, None) for q in (
        "abc1234 veiculo",
        "abc1c34 veiculo",
        "aaa0000 veiculo",
        "cpf xyz1234 veiculo",
        "chassi xyz1c34 veiculo",
        "renavam xyz1234 veiculo",
        "cep xyz1234 veiculo",
        "xyz12345 veiculo",
        "xyz12d4 veiculo",
        "xyz-12345 veiculo",
        "xy1234 veiculo",
        "veiculo")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_plate_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("plate_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["plate_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("legacy_query", "mercosul_query", "spaced_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_plate_equivalence(index, query,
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
        for arm in ("legacy_query", "mercosul_query",
                    "spaced_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
