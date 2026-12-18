"""Pre-registered synthetic battery-size fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/BATTERY_EQUIVALENCE.md): colloquial_query/code_query/
ansi_query Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Only 7 standard sizes exist, so each arm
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

from aurix.battery_equivalence import (
    search_battery_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

# (size, colloquial/ANSI query form, IEC/alias form,
#  ANSI/alias form, other-alias document form)
SIZES = (
    ("aaa", "palito", "lr03", "aaa", "palito"),
    ("aa", "pequena", "lr6", "aa", "pequena"),
    ("c", "media", "lr14", "c", "media"),
    ("d", "grande", "lr20", "d", "grande"),
    ("9v", "9 volts", "6lr61", "9v", "mn1604"),
    ("cr2032", "cr2032", "ecr2032", "dl2032", "cr2032"),
    ("lr44", "lr44", "a76", "ag13", "sr44"),
)
# code_query document forms (reverse of colloquial arm).
CODE_DOC = {
    "aaa": "palito", "aa": "pequena", "c": "media",
    "d": "grande", "9v": "9 volts", "cr2032": "dl2032",
    "lr44": "ag13",
}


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
    "palito",                          # no context (toothpick)
    "aa",                              # no context
    "pequena",                         # no context (adjective)
    "cr2032",                          # no context
    "pilha aaaa",                      # out of scope
    "pilha cr2025",                    # out-of-scope coin
    "pilha aa lr6",                    # two units, agreeing
    "pilha aa aaa",                    # two sizes
    "pilha palito de dente",           # toothpick context
    "bateria grande carro",            # car battery
    "bateria media celular",           # phone battery
    "pilha lr06",                      # non-IEC spelling
    "pilha 1,5v",                      # voltage, not size
    "pilha aa 4",                      # leftover number
    "pilha a a",                       # spaced label
    "bateria 9",                       # bare number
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

    index = _base_index("pilha")
    cases = []
    for size, colloquial, iec, _ansi, _doc in SIZES:
        doc_id = f"iec-doc-{size}"
        index.register("syn", doc_id, title="registro",
                       body=f"pilha {iec}")
        cases.append((f"pilha {colloquial}", doc_id))
    arms["colloquial_query"] = (index, cases)

    index = _base_index("bateria")
    cases = []
    for size, _colloquial, iec, _ansi, _doc in SIZES:
        doc_id = f"colloquial-doc-{size}"
        index.register("syn", doc_id, title="registro",
                       body=f"bateria {CODE_DOC[size]}")
        cases.append((f"bateria {iec}", doc_id))
    arms["code_query"] = (index, cases)

    index = _base_index("pilha")
    cases = []
    for size, _colloquial, _iec, ansi, doc in SIZES:
        doc_id = f"alias-doc-{size}"
        index.register("syn", doc_id, title="registro",
                       body=f"pilha {doc}")
        cases.append((f"pilha {ansi}", doc_id))
    arms["ansi_query"] = (index, cases)

    index = _base_index("pilha")
    cases = []
    for size, _colloquial, _iec, ansi, _doc in SIZES:
        doc_id = f"correct-doc-{size}"
        index.register("syn", doc_id, title=ansi,
                       body=f"pilha {ansi} {ansi}")
        cases.append((f"pilha {ansi}", doc_id))
    arms["correct"] = (index, cases)

    index = _base_index("pilha")
    arms["nonsense"] = (index, [
        (f"pilha {ansi}", None)
        for _size, _c, _i, ansi, _d in SIZES])
    arms["guard"] = (_base_index("pilha"),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("colloquial_query", "code_query", "ansi_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_battery_equivalence(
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
