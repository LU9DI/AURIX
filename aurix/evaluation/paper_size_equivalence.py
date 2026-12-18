"""Pre-registered synthetic paper-size fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/PAPER_SIZE_EQUIVALENCE.md): label_query/dims_query/
cm_query Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Only 13 standard sizes exist, so each arm
gets its own index (same-size documents in the other form
would satisfy AND and correctly suppress the rescue).
Repeaters share only the context word (boosted) so partial
match cannot identify targets.  Staging has no repo clone,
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

from aurix.paper_size_equivalence import (
    search_paper_size_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

# (label, width_mm, height_mm): the 13 table sizes.
SIZES = (
    ("a0", 841, 1189), ("a1", 594, 841), ("a2", 420, 594),
    ("a3", 297, 420), ("a4", 210, 297), ("a5", 148, 210),
    ("a6", 105, 148), ("a7", 74, 105), ("a8", 52, 74),
    ("a9", 37, 52), ("a10", 26, 37),
    ("carta", 216, 279), ("oficio", 216, 330),
)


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


def _cm(mm: int) -> str:
    whole, tenth = divmod(mm, 10)
    return str(whole) if tenth == 0 else f"{whole},{tenth}"


GUARD_QUERIES = (
    "a4",                              # no context (car)
    "papel a11",                       # invalid label
    "papel a 4",                       # spaced label
    "papel a4 a5",                     # two labels
    "papel a4 210x297",                # label + dims
    "papel 200x300 mm",                # off-table
    "papel 210x298 mm",                # off by one
    "papel 0210x297 mm",               # leading zero
    "papel -210x297 mm",               # negative
    "papel 210x297x5 mm",              # chained
    "papel 21x29,70 cm",               # two decimal digits
    "papel 21x29,7",                   # decimal, no unit
    "papel 210,0x297 mm",              # decimal mm
    "papel 8,5x11 polegadas",          # inches, out of scope
    "audi a4 papel",                   # vehicle context
    "carta correio papel",             # mail context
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

    index = _base_index("papel")
    cases = []
    for label, width, height in SIZES:
        doc_id = f"dims-doc-{label}"
        index.register("syn", doc_id, title="registro",
                       body=f"papel {width}x{height} mm")
        cases.append((f"papel {label}", doc_id))
    arms["label_query"] = (index, cases)

    index = _base_index("folha")
    cases = []
    for label, width, height in SIZES:
        doc_id = f"label-doc-{label}"
        doc_label = "letter" if label == "carta" else label
        index.register("syn", doc_id, title="registro",
                       body=f"folha {doc_label}")
        cases.append((f"folha {width}x{height} mm", doc_id))
    arms["dims_query"] = (index, cases)

    index = _base_index("papel")
    cases = []
    for label, width, height in SIZES:
        doc_id = f"label-doc-{label}"
        index.register("syn", doc_id, title="registro",
                       body=f"papel {label}")
        cases.append(
            (f"papel {_cm(width)}x{_cm(height)} cm", doc_id))
    arms["cm_query"] = (index, cases)

    index = _base_index("papel")
    cases = []
    for label, width, height in SIZES:
        doc_id = f"correct-doc-{label}"
        index.register("syn", doc_id, title=label,
                       body=f"papel {label} {label}")
        cases.append((f"papel {label}", doc_id))
    arms["correct"] = (index, cases)

    index = _base_index("papel")
    arms["nonsense"] = (index, [
        (f"papel {label}", None)
        for label, _, _ in SIZES[:10]])
    arms["guard"] = (_base_index("papel"),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("label_query", "dims_query", "cm_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_paper_size_equivalence(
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
