"""Pre-registered synthetic cattle-arroba fixture.

NEW synthetic data, deterministic; spent holdouts
untouched.  Gate frozen BEFORE first execution
(docs/CATTLE_ARROBA_EQUIVALENCE.md, sha256
d8d5e68a1794ee8a805997ca277ecbd6bf717fd88f10cb7d109797077e89966a,
recorded in MANIFEST-night44.md): arroba_query /
kg_query / quilos_query / attached_query Recall@10 delta
>= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
Repeaters share only the context token (boosted) so
partial match cannot identify targets.  Staging has
no repo clone, so a tiny standalone AND/relaxed index
stands in for ContentIndex (same
search/vocabulary_report surface); re-check against
the live API before publication.  Synthetic only;
promotion = real corpus + Lucas.
"""

from __future__ import annotations

import itertools
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.cattle_arroba_equivalence import (
    search_cattle_arroba_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("boi", "vaca", "novilho", "nelore")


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
    "18 arrobas",                    # no context
    "270 kg",                        # no context
    "boi 18",                        # bare number refused
    "boi 18@",                       # @ dropped: bare
    "boi 13 arrobas",                # off-table, no snap
    "boi 21 arrobas",                # off-table
    "boi 16,5 arrobas",              # half: off-table
    "boi 200 kg",                    # off-table kg
    "boi 272 kg",                    # off-table kg
    "boi 18 arrobas 20 arrobas",     # two weights
    "boi 018 arrobas",               # leading zero
    "boi 0 arrobas",                 # zero
    "boi peso vivo 270 kg",          # live-weight sense
    "boi rendimento 18 arrobas",     # yield sense
    "email boi 18 arrobas",          # digital sense
    "cafe boi 18 arrobas",           # other-goods arroba
    "saca boi 270 kg",               # other-goods sense
    "porco 270 kg boi",              # other animal
    "boi 18 arrobas tonelada",       # other system
    "boi 270 kg gramas",             # other system
    "boi 18 arrobas preco",          # price sense
    "boi dezoito arrobas",           # spelled number
    "boi 18 arrobas 2024",           # leftover number
)

# (arrobas, kg) — the full closed table.
_ROWS = (
    (6, 90), (8, 120), (10, 150), (12, 180),
    (14, 210), (15, 225), (16, 240), (17, 255),
    (18, 270), (19, 285), (20, 300), (22, 330))
_ARROBA_CASES = tuple((f"{a} arrobas", f"{k} kg")
                      for a, k in _ROWS)
_KG_CASES = tuple((f"{k} kg", f"{a} arrobas")
                  for a, k in _ROWS)
_QUILOS_CASES = tuple((f"{k} quilos", f"{a} arrobas")
                      for a, k in _ROWS)
_ATTACHED_CASES = tuple((f"{k}kg", f"{a} arrobas")
                        for a, k in _ROWS)


def _base_index() -> TinyIndex:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral item{i}")
    for ctx in CONTEXTS:
        for i in range(30):
            index.register(
                "syn", f"repeater-{ctx}-{i}",
                title=f"{ctx} {ctx}",
                body=f"{ctx} registro geral")
    return index


def _arm(cases, prefix):
    index = _base_index()
    out = []
    for idx, ((query_form, doc_form), ctx) in enumerate(
            zip(cases, itertools.cycle(CONTEXTS))):
        doc_id = f"{prefix}-doc-{idx}"
        index.register("syn", doc_id, title="registro",
                       body=f"{doc_form} {ctx} lote")
        out.append((f"{query_form} {ctx}", doc_id))
    return index, out


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}
    arms["arroba_query"] = _arm(_ARROBA_CASES, "arroba")
    arms["kg_query"] = _arm(_KG_CASES, "kg")
    arms["quilos_query"] = _arm(_QUILOS_CASES, "quilos")
    arms["attached_query"] = _arm(_ATTACHED_CASES, "att")

    index = _base_index()
    cases = []
    for idx, ((arr, _), ctx) in enumerate(
            zip(_ROWS, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"{arr} arrobas {ctx} {ctx}")
        cases.append((f"{arr} arrobas {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"18 arrobas {ctx}", None) for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("arroba_query", "kg_query", "quilos_query",
                "attached_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_cattle_arroba_equivalence(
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
