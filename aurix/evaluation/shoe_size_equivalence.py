"""Pre-registered synthetic shoe-size fixture.

NEW synthetic data, deterministic; spent holdouts
untouched.  Gate frozen BEFORE first execution
(docs/SHOE_SIZE_EQUIVALENCE.md, sha256
461cee00bc50b3ba39f63a8ff5224d23090526c6ae6ebcfd5e1984458e0d60ed,
recorded in MANIFEST-night41.md): br_query /
eu_query / cm_query / bare_query Recall@10 delta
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

from aurix.shoe_size_equivalence import (
    search_shoe_size_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
CONTEXTS = ("tenis", "sapato", "calcado", "chuteira")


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
    "42 br",                         # no context
    "eu 44",                         # no context
    "28,0 cm",                       # no context
    "tenis 32",                      # off-table BR
    "tenis 46",                      # off-table BR
    "tenis eu 48",                   # off-table EU
    "tenis 28,5 cm",                 # off-table cm, no snap
    "tenis 285 mm",                  # off-table mm
    "tenis 42,5",                    # decimal/half size
    "tenis 42 eu 44",                # two sizes
    "tenis 42 us 10",                # US system refused
    "tenis infantil 28",             # child scale
    "sapato salto 38",               # heel sense
    "camiseta tenis 42",             # clothing sense
    "tenis quadra 42",               # sport sense
    "tenis 042",                     # leading zero
    "tenis 0",                       # zero
    "tenis quarenta",                # spelled number
    "tenis 42 2020",                 # leftover number
    "tenis 28,05 cm",                # hundredths cm
)

# (br, eu, cm) subset of the closed table; comma
# forms in queries/docs simulate real PT-BR texts.
_ROWS = (
    (33, 35, "22,0"), (34, 36, "22,7"),
    (35, 37, "23,3"), (36, 38, "24,0"),
    (37, 39, "24,7"), (38, 40, "25,3"),
    (39, 41, "26,0"), (40, 42, "26,7"),
    (41, 43, "27,3"), (42, 44, "28,0"),
    (43, 45, "28,7"), (44, 46, "29,3"),
)
_BR_CASES = tuple((f"{br} br", f"eu {eu}")
                  for br, eu, _ in _ROWS)
_EU_CASES = tuple((f"eu {eu}", f"{br} br")
                  for br, eu, _ in _ROWS)
_CM_CASES = tuple((f"{cm} cm", f"{br} br")
                  for br, _, cm in _ROWS)
_BARE_CASES = tuple((f"tamanho {br}", f"eu {eu}")
                    for br, eu, _ in _ROWS)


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
    arms["br_query"] = _arm(_BR_CASES, "br")
    arms["eu_query"] = _arm(_EU_CASES, "eu")
    arms["cm_query"] = _arm(_CM_CASES, "cm")
    arms["bare_query"] = _arm(_BARE_CASES, "bare")

    index = _base_index()
    cases = []
    for idx, ((br, _, _), ctx) in enumerate(
            zip(_ROWS, itertools.cycle(CONTEXTS))):
        doc_id = f"correct-doc-{idx}"
        index.register(
            "syn", doc_id, title=ctx,
            body=f"{br} br {ctx} {ctx}")
        cases.append((f"{br} br {ctx}", doc_id))
    arms["correct"] = (index, cases)

    arms["nonsense"] = (_base_index(), [
        (f"42 br {ctx}", None) for ctx in CONTEXTS])
    arms["guard"] = (_base_index(),
                     [(q, None) for q in GUARD_QUERIES])
    return arms


_RESCUE_ARMS = ("br_query", "eu_query", "cm_query",
                "bare_query")


def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_shoe_size_equivalence(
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
