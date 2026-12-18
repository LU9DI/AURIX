"""Pre-registered synthetic musical-note fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/MUSICAL_NOTE_EQUIVALENCE.md): solfejo_query/
letter_query/freq_query Recall@10 delta >= +0.50, sign
p < 0.01, no baseline-only, correct/nonsense/guard
identical, rescue p95 < 80 ms.  Repeaters share only the
context word (boosted) so partial match cannot identify
targets.  Staging has no repo clone, so a tiny standalone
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

from aurix.musical_note_equivalence import (
    _TABLE, search_musical_note_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
MIDIS = tuple(sorted(_TABLE))  # natural notes oct 3..5, n=21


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
    "la4",                      # no context
    "a4",                       # no context (paper size)
    "440 hz",                   # no context
    "nota papel a4",            # A4 sheet context
    "nota fiscal la4",          # nota fiscal
    "nota prova la4",           # school grade
    "nota do#4",                # accidental
    "nota c#4",                 # accidental
    "nota sib3",                # accidental (si bemol)
    "nota do sustenido 4",      # accidental spelled out
    "nota la2",                 # octave below table
    "nota a6",                  # octave above table
    "nota 442 hz",              # non-A440 tuning, no snap
    "nota 261,630 hz",          # trailing-zero frequency
    "nota la4 a4",              # two units, agreeing
    "nota la4 corda 2",         # leftover number
)


def _base_index() -> TinyIndex:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral item{i}")
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="nota nota",
            body="nota registro geral")
    return index


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}

    index = _base_index()
    cases = []
    for m in MIDIS:
        solfejo, letter, _f = _TABLE[m]
        doc_id = f"letter-doc-{m}"
        index.register("syn", doc_id, title="registro",
                       body=f"nota {letter}")
        cases.append((f"nota {solfejo}", doc_id))
    arms["solfejo_query"] = (index, cases)

    index = _base_index()
    cases = []
    for m in MIDIS:
        _s, letter, freq = _TABLE[m]
        doc_id = f"freq-doc-{m}"
        index.register("syn", doc_id, title="registro",
                       body=f"nota {freq} hz")
        cases.append((f"nota {letter}", doc_id))
    arms["letter_query"] = (index, cases)

    index = _base_index()
    cases = []
    for m in MIDIS:
        _s, _l, freq = _TABLE[m]
        doc_id = f"midi-doc-{m}"
        index.register("syn", doc_id, title="registro",
                       body=f"nota midi {m}")
        cases.append((f"nota {freq} hz", doc_id))
    arms["freq_query"] = (index, cases)

    index = _base_index()
    cases = []
    for m in MIDIS:
        solfejo, _l, _f = _TABLE[m]
        doc_id = f"correct-doc-{m}"
        index.register("syn", doc_id, title=solfejo,
                       body=f"nota {solfejo} {solfejo}")
        cases.append((f"nota {solfejo}", doc_id))
    arms["correct"] = (index, cases)

    index = _base_index()
    arms["nonsense"] = (index, [
        (f"nota {_TABLE[m][0]}", None) for m in MIDIS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("solfejo_query", "letter_query", "freq_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_musical_note_equivalence(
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
