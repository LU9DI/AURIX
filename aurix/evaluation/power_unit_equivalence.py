"""Pre-registered synthetic engine-power fixture.

NEW synthetic data, deterministic; spent holdouts
untouched.  Gate frozen BEFORE first execution
(docs/POWER_UNIT_EQUIVALENCE.md, sha256
6631ea7f0681a2d8e6a2345414bc735e50eee34cf90e05af7704f14bf6d14888,
recorded in MANIFEST-night39.md): cv_query / kw_query /
hp_query Recall@10 delta >= +0.50, sign p < 0.01, no
baseline-only, correct/nonsense/guard identical, rescue
p95 < 80 ms.  Repeaters share only the context token
(boosted) so partial match cannot identify targets.
Staging has no repo clone, so a tiny standalone
AND/relaxed index stands in for ContentIndex (same
search/vocabulary_report surface); re-check against the
live API before publication.  Synthetic only; promotion
= real corpus + Lucas.
"""

from __future__ import annotations

import itertools
import math
import re
import time
import unicodedata
from collections import Counter
from typing import Any

from aurix.power_unit_equivalence import (
    search_power_unit_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("potencia", "motor", "carro", "moto",
            "veiculo", "automovel")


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
    "100 cv",                       # no context
    "73,5 kw",                      # no context
    "potencia 101 cv",              # off-ladder cv
    "potencia 73,6 kw",             # off-table kW
    "potencia 99 hp",               # off-table hp
    "potencia 100 cv 200 cv",       # two powers
    "potencia 100 cv curriculo",    # cv other sense
    "motor 100 hp impressora",      # hp brand sense
    "potencia 100 kw consumo",      # energy sense
    "potencia 100 kwh",             # energy unit
    "potencia 73500 watts",         # off-table unit
    "potencia 73,55 kw",            # hundredths
    "potencia 0100 cv",             # leading zero
    "potencia 0 cv",                # zero
    "potencia 100 cv 2020",         # leftover number
    "potencia cem cv",              # spelled number
    "carro torque 100 cv",          # different quantity
    "potencia 100",                 # no unit
)

# (cv, kw, hp) subset of the closed table; comma forms
# in queries/docs simulate real PT-BR spec sheets.
_ROWS = (
    (60, "44,1", "59,2"), (80, "58,8", "78,9"),
    (100, "73,5", "98,6"), (120, "88,3", "118,4"),
    (140, "103,0", "138,1"), (150, "110,3", "147,9"),
    (170, "125,0", "167,7"), (200, "147,1", "197,3"),
    (240, "176,5", "236,7"), (300, "220,6", "295,9"),
    (350, "257,4", "345,2"), (400, "294,2", "394,5"),
)
_CV_CASES = tuple((f"{cv} cv", f"{kw} kw")
                  for cv, kw, _ in _ROWS)
_KW_CASES = tuple((f"{kw} kw", f"{cv} cv")
                  for cv, kw, _ in _ROWS)
_HP_CASES = tuple((f"{hp} hp", f"{cv} cv")
                  for cv, _, hp in _ROWS)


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
                       body=f"{doc_form} {ctx} azul")
        out.append((f"{query_form} {ctx}", doc_id))
    return index, out


def build_arms() -> dict[str, tuple[TinyIndex, list]]:
    arms: dict[str, tuple[TinyIndex, list]] = {}
    arms["cv_query"] = _arm(_CV_CASES, "cv")
    arms["kw_query"] = _arm(_KW_CASES, "kw")
    arms["hp_query"] = _arm(_HP_CASES, "hp")

    index = _base_index()
    cases = []
    for idx, ((cv, _, _), ctx) in enumerate(
            zip(_ROWS, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"{cv} cv {ctx} {ctx}")
        cases.append((f"{cv} cv {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"100 cv {ctx}", None) for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("cv_query", "kw_query", "hp_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_power_unit_equivalence(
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
