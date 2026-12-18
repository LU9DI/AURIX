"""Pre-registered synthetic CEP equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/CEP_EQUIVALENCE.md): hyphen/concat/spaced arms
Recall@10 delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Synthetic only; promotion = real consenting corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.cep_equivalence import search_cep_equivalence
from aurix.content_index import ContentIndex


def _cep(i: int, offset: int) -> str:
    # Hardcoded arithmetic table, not the module's logic.
    return f"{1000 + offset + 37 * i:05d}{100 + i:03d}"


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for i in range(30):
        index.register("syn", f"repeater-{i}",
                       title="endereco endereco endereco",
                       body="endereco contexto geral")
    arms: dict[str, list] = {"hyphen_query": [],
                             "concat_query": [],
                             "spaced_query": [], "correct": []}
    for i in range(20):
        cep = _cep(i, 0)
        index.register("syn", f"anchored-{i}",
                       title=f"cep {cep} endereco",
                       body=f"endereco registro detalhe{i}")
        arms["hyphen_query"].append(
            (f"{cep[:5]}-{cep[5:]} endereco", f"anchored-{i}"))
        arms["correct"].append(
            (f"cep {cep} endereco", f"anchored-{i}"))
        cep = _cep(i, 3000)
        index.register("syn", f"hyphen-{i}",
                       title=f"{cep[:5]}-{cep[5:]} endereco",
                       body=f"endereco registro detalhe{i}")
        arms["concat_query"].append(
            (f"cep {cep} endereco", f"hyphen-{i}"))
        cep = _cep(i, 6000)
        index.register("syn", f"concat-{i}",
                       title=f"{cep} endereco",
                       body=f"endereco registro detalhe{i}")
        arms["spaced_query"].append(
            (f"cep {cep[:5]} {cep[5:]} endereco",
             f"concat-{i}"))
    arms["nonsense"] = [
        (f"9{9000 + i:04d}-{900 + i:03d} endereco", None)
        for i in range(10)]
    arms["guard"] = [(q, None) for q in (
        "01310100 endereco",
        "01310 100 endereco",
        "00000-000 endereco",
        "cep 11111111 endereco",
        "cpf 01310100 endereco",
        "telefone 01310-100 endereco",
        "protocolo 01310100 endereco",
        "01310-1000 endereco",
        "cep 013101000 endereco",
        "pedido 01310-100 endereco",
        "cep 0131-0100 endereco",
        "endereco")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_cep_equivalence(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("cep_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["cep_equivalence"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("hyphen_query", "concat_query", "spaced_query"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_cep_equivalence(index, query,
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
        for arm in ("hyphen_query", "concat_query",
                    "spaced_query")) and all(
        out[f"{arm}_identical"] == out[f"n_{arm}"]
        for arm in ("correct", "nonsense", "guard")) and (
        out["rescue_p95_ms"] < 80)
    return out
