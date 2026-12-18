"""Pre-registered synthetic wire-gauge fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/WIRE_GAUGE_EQUIVALENCE.md): awg_query/area_query/
diameter_query Recall@10 delta >= +0.50, sign p < 0.01,
no baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Repeaters share only the context word
(boosted) so partial match cannot identify targets.
Staging has no repo clone, so a tiny standalone
AND/relaxed index stands in for ContentIndex (same
search/vocabulary_report surface); re-check against the
live API before publication.  Synthetic only; promotion =
real corpus + Lucas.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.wire_gauge_equivalence import (
    _TABLE, search_wire_gauge_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
GAUGES = tuple(sorted(_TABLE))  # AWG 4..23, n=20


def _tokens(text: str) -> list[str]:
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c)).lower()
    return _TOKEN_RE.findall(folded)


class TinyIndex:
    """Standalone AND/relaxed index for the staging gate."""

    def __init__(self) -> None:
        self._docs: list[dict[str, Any]] = []
        self._vocab: set[str] = set()

    def register(self, source: str, doc_id: str, *,
                 title: str, body: str) -> None:
        counts = Counter(_tokens(title) + _tokens(body))
        self._vocab.update(counts)
        self._docs.append({"source": source, "id": doc_id,
                           "counts": counts})

    def vocabulary_report(self, query: str) -> dict:
        return {"oov_terms": [t for t in _tokens(query)
                              if t not in self._vocab]}

    def search(self, query: str, *, limit: int = 10,
               ranking: str = "current",
               candidates: str = "relaxed"
               ) -> list[dict[str, Any]]:
        terms = list(dict.fromkeys(_tokens(query)))
        hits = []
        for doc in self._docs:
            present = [t for t in terms
                       if doc["counts"].get(t)]
            if candidates == "and" and len(present) < len(terms):
                continue
            if not present:
                continue
            score = sum(doc["counts"][t] for t in present)
            hits.append((-score, doc["id"],
                         {"source": doc["source"],
                          "id": doc["id"], "score": score}))
        hits.sort(key=lambda h: (h[0], h[1]))
        return [h[2] for h in hits[:limit]]


GUARD_QUERIES = (
    "12 awg",                          # no context
    "3,31 mm2",                        # no context
    "fio 2,5 mm2",                     # commercial, off-table
    "fio 4 mm2",                       # commercial, off-table
    "fio 24 awg",                      # outside 4..23
    "fio 2 awg",                       # outside 4..23
    "fio 12",                          # bare number, ambiguous
    "bitola 12",                       # bare number, ambiguous
    "fio 3,31",                        # bare area, no unit
    "fio 12 awg 3,31 mm2",             # two units, agreeing
    "fio 12 awg 14 awg",               # two gauges
    "agulha 12 awg fio",               # needle-gauge context
    "espingarda calibre fio 12 awg",   # shotgun context
    "chapa fio 12 awg",                # sheet-metal context
    "fio 12 awg 220v",                 # leftover number
    "fio 3,310 mm2",                   # trailing-zero area
)


def _base_index(context: str) -> TinyIndex:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title=f"{context} {context}",
            body=f"{context} registro geral")
    return index


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}

    index = _base_index("fio")
    cases = []
    for n in GAUGES:
        area, _dia = _TABLE[n]
        doc_id = f"area-doc-{n}"
        index.register("syn", doc_id, title="registro",
                       body=f"fio {area} mm2")
        cases.append((f"fio {n} awg", doc_id))
    arms["awg_query"] = (index, cases)

    index = _base_index("cabo")
    cases = []
    for n in GAUGES:
        area, _dia = _TABLE[n]
        doc_id = f"awg-doc-{n}"
        index.register("syn", doc_id, title="registro",
                       body=f"cabo {n} awg")
        cases.append((f"cabo {area} mm2", doc_id))
    arms["area_query"] = (index, cases)

    index = _base_index("fio")
    cases = []
    for n in GAUGES:
        area, dia = _TABLE[n]
        doc_id = f"word-doc-{n}"
        index.register(
            "syn", doc_id, title="registro",
            body=f"fio {area} milimetros quadrados")
        cases.append((f"fio {dia} mm", doc_id))
    arms["diameter_query"] = (index, cases)

    index = _base_index("fio")
    cases = []
    for n in GAUGES:
        doc_id = f"correct-doc-{n}"
        index.register("syn", doc_id, title=f"{n} awg",
                       body=f"fio {n} awg {n} awg")
        cases.append((f"fio {n} awg", doc_id))
    arms["correct"] = (index, cases)

    index = _base_index("fio")
    arms["nonsense"] = (index, [
        (f"fio {n} awg", None) for n in GAUGES])
    arms["guard"] = (_base_index("fio"),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("awg_query", "area_query", "diameter_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_wire_gauge_equivalence(
                index, query, limit=10)
            if arm in _RESCUE_ARMS:
                latencies.append(
                    (time.perf_counter() - start) * 1000)
            base_ids = [h["id"] for h in baseline]
            rescue_ids = [h["id"] for h in rescued]
            if target is not None:
                base_hits += target in base_ids
                rescue_hits += target in rescue_ids
                only_base += (target in base_ids
                              and target not in rescue_ids)
            identical += base_ids == rescue_ids
        n = len(cases)
        entry: dict[str, Any] = {"n": n, "identical": identical}
        if arm in _RESCUE_ARMS or arm == "correct":
            entry["baseline_recall@10"] = base_hits / n
            entry["rescue_recall@10"] = rescue_hits / n
            entry["delta"] = (rescue_hits - base_hits) / n
            entry["only_baseline"] = only_base
            wins = rescue_hits - base_hits + only_base
            discordant = wins + only_base
            entry["sign_p"] = (
                sum(math.comb(discordant, k)
                    for k in range(wins, discordant + 1))
                / 2 ** discordant if discordant else 1.0)
        report[arm] = entry
    latencies.sort()
    report["rescue_p95_ms"] = latencies[
        min(len(latencies) - 1,
            math.ceil(0.95 * len(latencies)) - 1)]
    report["pass"] = (
        all(report[a]["delta"] >= 0.50
            and report[a]["sign_p"] < 0.01
            and report[a]["only_baseline"] == 0
            for a in _RESCUE_ARMS)
        and all(report[a]["identical"] == report[a]["n"]
                for a in ("correct", "nonsense", "guard"))
        and report["rescue_p95_ms"] < 80)
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(run_gate(), indent=2))
