"""Pre-registered synthetic phone equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/PHONE_EQUIVALENCE.md): formatted/concat/intl arms
Recall@10 delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Synthetic only; promotion = real consenting corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.phone_equivalence import search_phone_equivalence

# Hardcoded so the fixture does not borrow the module's table.
_DDDS = (11, 21, 31, 41, 51, 61, 71, 81, 91, 19,
         27, 48, 62, 85, 98, 13, 35, 43, 65, 84)


def _number(i: int, offset: int) -> tuple[str, str]:
    ddd = str(_DDDS[i])
    sub = f"9{7000 + offset + i:04d}{1000 + offset + i:04d}"
    return ddd, sub


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for i in range(30):
        index.register("syn", f"repeater-{i}",
                       title="contato contato contato",
                       body="contato contexto geral")
    arms: dict[str, list] = {"formatted_query": [],
                             "concat_query": [],
                             "intl_query": [], "correct": []}
    for i in range(20):
        ddd, sub = _number(i, 0)
        index.register("syn", f"intlconcat-{i}",
                       title=f"55{ddd}{sub} contato",
                       body=f"contato registro detalhe{i}")
        arms["formatted_query"].append(
            (f"({ddd}) {sub[:5]}-{sub[5:]} contato",
             f"intlconcat-{i}"))
        arms["correct"].append(
            (f"55{ddd}{sub} contato", f"intlconcat-{i}"))
        ddd, sub = _number(i, 100)
        index.register("syn", f"formatted-{i}",
                       title=f"({ddd}) {sub[:5]}-{sub[5:]} contato",
                       body=f"contato registro detalhe{i}")
        arms["concat_query"].append(
            (f"telefone {ddd}{sub} contato", f"formatted-{i}"))
        ddd, sub = _number(i, 200)
        index.register("syn", f"split-{i}",
                       title=f"{ddd} 9 {sub[1:5]} {sub[5:]} contato",
                       body=f"contato registro detalhe{i}")
        arms["intl_query"].append(
            (f"+55 {ddd} {sub[:5]}-{sub[5:]} contato",
             f"split-{i}"))
    arms["nonsense"] = [
        (f"(11) 90000-{1000 + i:04d} contato", None)
        for i in range(10)]
    arms["guard"] = [(q, None) for q in (
        "11987654321 contato",
        "(20) 98765-4321 contato",
        "(11) 88765-4321 contato",
        "(11) 6456-7890 contato",
        "cpf 11987654321 contato",
        "(11) 98765-4321 ramal 123 contato",
        "0800 123 4567 contato",
        "(11) 98765 contato",
        "protocolo 11987654321 contato",
        "cep 01310100 contato",
        "(11) 98765-43210 contato",
        "+54 11 98765-4321 contato")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_phone_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("phone_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["phone_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("formatted_query", "concat_query", "intl_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_phone_equivalence(index, query,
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
        for arm in ("formatted_query", "concat_query",
                    "intl_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
