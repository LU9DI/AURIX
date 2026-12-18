"""Pre-registered synthetic broadband-speed fixture.

NEW synthetic data, deterministic; spent holdouts
untouched.  Gate frozen BEFORE first execution
(docs/BROADBAND_SPEED_EQUIVALENCE.md): mega_query /
mbps_query / giga_query Recall@10 delta >= +0.50,
sign p < 0.01, no baseline-only, correct/nonsense/
guard identical, rescue p95 < 80 ms.  Repeaters share
only the context noun (boosted) so partial match
cannot identify targets.  Staging has no repo clone,
so a tiny standalone AND/relaxed index stands in for
ContentIndex (same search/vocabulary_report surface);
re-check against the live API before publication.
Synthetic only; promotion = real corpus + Lucas.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.broadband_speed_equivalence import (
    search_broadband_speed_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("internet", "fibra", "velocidade", "download",
            "upload", "banda", "wifi", "plano")
VALUES = (50, 100, 200, 300, 400, 500, 700, 900)
assert len(CONTEXTS) == len(VALUES)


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
    "500 mega",                     # no context
    "arquivo 500 mega",             # storage bytes
    "internet 500 mb",              # byte unit, not speed
    "internet 123 mega",            # off-ladder, no snap
    "internet 3 giga",              # off-ladder, no snap
    "internet 1,5 giga",            # decimal
    "internet 500 mega 300 mega",   # two speeds
    "internet quinhentos mega",     # spelled, out of scope
    "celular plano 500 mega dados",  # data allowance
    "internet 500 mega 2026",       # leftover number
    "memoria 16 giga internet",     # RAM bytes
    "internet 500-600 mega",        # range
    "franquia 500 mega internet",   # data allowance
    "internet 500 gigabytes",       # byte unit spelled
    "download arquivo 500 mega",    # file, not plan
    "ssd 500 mega internet",        # storage bytes
)


def _base_index() -> TinyIndex:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral item{i}")
    for noun in CONTEXTS:
        for i in range(30):
            index.register(
                "syn", f"repeater-{noun}-{i}",
                title=f"{noun} {noun}",
                body=f"{noun} registro geral")
    return index


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}

    index = _base_index()
    cases = []
    for value, noun in zip(VALUES, CONTEXTS):
        doc_id = f"mbps-doc-{value}"
        index.register("syn", doc_id, title="registro",
                       body=f"{noun} {value} mbps azul")
        cases.append((f"{noun} {value} mega", doc_id))
    arms["mega_query"] = (index, cases)

    index = _base_index()
    cases = []
    for value, noun in zip(VALUES, CONTEXTS):
        doc_id = f"mega-doc-{value}"
        index.register("syn", doc_id, title="registro",
                       body=f"{noun} {value} mega azul")
        cases.append((f"{noun} {value} mbps", doc_id))
    arms["mbps_query"] = (index, cases)

    index = _base_index()
    cases = []
    # (context, query form, listing form)
    giga_cases = (
        ("internet", "1 giga", "1000 mega"),
        ("fibra", "1 giga", "1000 mbps"),
        ("velocidade", "2 giga", "2000 mega"),
        ("download", "2 giga", "2000 mbps"),
        ("upload", "1 giga", "1 gbps"),
        ("banda", "2 giga", "2 gbps"),
        ("wifi", "1 giga", "1000 megas"),
    )
    for i, (noun, query_form, doc_form) in enumerate(
            giga_cases):
        doc_id = f"giga-doc-{i}"
        index.register("syn", doc_id, title="registro",
                       body=f"{noun} {doc_form} azul")
        cases.append((f"{noun} {query_form}", doc_id))
    arms["giga_query"] = (index, cases)

    index = _base_index()
    cases = []
    for value, noun in zip(VALUES, CONTEXTS):
        doc_id = f"correct-doc-{value}"
        index.register(
            "syn", doc_id, title=noun,
            body=f"{noun} {value} mega {noun}")
        cases.append((f"{noun} {value} mega", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"{n} {v} mega", None)
        for v, n in zip(VALUES, CONTEXTS)])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("mega_query", "mbps_query", "giga_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_broadband_speed_equivalence(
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
