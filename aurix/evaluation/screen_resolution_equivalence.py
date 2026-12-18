"""Pre-registered synthetic screen-resolution fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/SCREEN_RESOLUTION_EQUIVALENCE.md): label/dims/name
arms Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Repeaters share the context word
(title-boosted) but no resolution token, so partial match
cannot identify targets.  Synthetic only; promotion =
real corpus + Lucas.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.screen_resolution_equivalence import (
    search_screen_resolution_equivalence)

# (height, width, primary marketing name)
_NAMED = ((720, 1280, "hd"), (1080, 1920, "full hd"),
          (1440, 2560, "qhd"), (2160, 3840, "4k"),
          (4320, 7680, "8k"))
_CONTEXTS = {
    "label_query": ("monitor", "notebook", "projetor",
                    "display"),
    "dims_query": ("tv", "televisao", "painel", "tela"),
    "name_query": ("celular", "camera", "video",
                   "resolucao"),
}


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for contexts in _CONTEXTS.values():
        for context in contexts:
            for i in range(30):
                index.register(
                    "syn", f"repeater-{context}-{i}",
                    title=f"{context} {context} {context}",
                    body=f"{context} aparelho modelo "
                         f"registro contexto geral")
    arms: dict[str, list] = {arm: [] for arm in _CONTEXTS}
    arms["correct"] = []
    for arm, contexts in _CONTEXTS.items():
        for context in contexts:
            for height, width, name in _NAMED:
                doc_id = f"{arm}-{context}-{height}"
                if arm == "label_query":
                    title = f"{width}x{height} {context}"
                    query = f"{context} {height}p"
                    arms["correct"].append(
                        (f"{context} {width}x{height}", doc_id))
                elif arm == "dims_query":
                    title = f"{name} {context}"
                    query = f"{context} {width}x{height}"
                else:
                    title = f"{height}p {context}"
                    query = f"{context} {name}"
                index.register(
                    "syn", doc_id, title=title,
                    body=f"{context} registro detalhe{height}")
                arms[arm].append((query, doc_id))
    arms["nonsense"] = [
        (f"{context} {height}p", None)
        for context, height in (
            ("monitor", 144), ("tv", 240), ("celular", 360),
            ("notebook", 144), ("painel", 240),
            ("camera", 360), ("projetor", 240),
            ("tela", 144), ("video", 240),
            ("display", 360))]
    arms["guard"] = [(q, None) for q in (
        "4k corrida",
        "hd externo",
        "monitor 2k",
        "tv wqhd",
        "monitor 1080i",
        "monitor 900p",
        "monitor 1920x1200",
        "monitor 1080x1920",
        "monitor 4096x2160",
        "monitor 1920x1080x60",
        "monitor 4k 3840x2160",
        "monitor 01280x720",
        "monitor -1920x1080",
        "monitor 1920,5x1080",
        "monitor 1080p60",
        "monitor sd")]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_screen_resolution_equivalence(
        index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("screen_resolution_equivalence",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["screen_resolution_equivalence"] is False
        for h in hits)


_ARMS = ("label_query", "dims_query", "name_query")


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in _ARMS:
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_screen_resolution_equivalence(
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
