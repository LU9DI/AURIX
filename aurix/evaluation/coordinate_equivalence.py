"""Pre-registered synthetic coordinate-equivalence fixture.

NEW synthetic data, deterministic; spent holdouts untouched.
Gate frozen BEFORE first execution
(docs/COORDINATE_EQUIVALENCE.md): dms_query/decimal_query
Recall@10 delta >= +0.50, sign p < 0.01, no baseline-only,
correct/nonsense/guard identical, rescue p95 < 80 ms.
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

from aurix.coordinate_equivalence import (
    search_coordinate_equivalence)

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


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


def _pairs(lon_base: int, shift: int = 0) -> list[tuple[tuple, tuple]]:
    pairs = []
    for i in range(20):
        lat = (5 + i, (11 + shift + 7 * i) % 60,
               (13 * i + 2 + shift) % 60)
        lon = (lon_base + i, (17 + shift + 11 * i) % 60,
               (29 * i + 5 + shift) % 60)
        pairs.append((lat, lon))
    return pairs


def _dms_text(lat: tuple, lon: tuple) -> str:
    return (f"{lat[0]}°{lat[1]:02d}'{lat[2]:02d}\"S "
            f"{lon[0]}°{lon[1]:02d}'{lon[2]:02d}\"O")


def _dms_word_query(lat: tuple, lon: tuple) -> str:
    return (f"coordenadas {lat[0]} graus {lat[1]} minutos "
            f"{lat[2]} segundos sul {lon[0]} graus "
            f"{lon[1]} minutos {lon[2]} segundos oeste")


def _dec_text(lat: tuple, lon: tuple) -> str:
    def dec(axis: tuple) -> str:
        arcsec = axis[0] * 3600 + axis[1] * 60 + axis[2]
        return f"-{arcsec / 3600:.4f}"
    return f"{dec(lat)} {dec(lon)}"


GUARD_QUERIES = (
    "23°33'02\"S 46°38'00\"O",                       # no context
    "coordenadas 23.5506 46.6333",                   # bare positive
    "coordenadas 23°33'02\"S",                       # single axis
    "coordenadas 46°38'00\"O 23°33'02\"S",           # swapped
    "coordenadas 23°60'02\"S 46°38'00\"O",           # minutes 60
    "coordenadas 23°33'60\"S 46°38'00\"O",           # seconds 60
    "coordenadas 91°00'00\"N 46°38'00\"O",           # lat > 90
    "coordenadas 90°01'00\"N 46°38'00\"O",           # pole+minutes
    "coordenadas 23°33'02.5\"S 46°38'00\"O",         # decimal sec
    "coordenadas 23 33 02 sul 46 38 00 oeste",       # plain triples
    "coordenadas 23°33'02\"S -46.6333",              # mixed forms
    "coordenadas -23.5506 norte -46.6333 oeste",     # sign vs hemi
    "coordenadas -23.55 -46.63",                     # too coarse
    "coordenadas -023.5506 -46.6333",                # leading zero
    "coordenadas -0.0000 -0.0000",                   # placeholder
    "coordenadas -23.550694 -46.6333",               # .5" boundary
)


def build_fixture() -> tuple[TinyIndex, dict[str, list]]:
    index = TinyIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}",
                       title=f"geral{i}",
                       body=f"contexto geral nota item{i}")
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="coordenadas coordenadas coordenadas",
            body="coordenadas registro geral")
    arms: dict[str, list] = {"dms_query": [],
                             "decimal_query": [],
                             "correct": []}
    # Disjoint pair sets per arm: a same-form document for
    # the same point would satisfy AND and (correctly)
    # suppress the rescue.
    for i, (lat, lon) in enumerate(_pairs(35)):
        dec_id = f"dec-doc-{i}"
        index.register("syn", dec_id, title="registro",
                       body=f"coordenadas {_dec_text(lat, lon)}")
        arms["dms_query"].append(
            (_dms_word_query(lat, lon), dec_id))
        if i % 2 == 1:
            arms["correct"].append(
                (f"coordenadas {_dec_text(lat, lon)}", dec_id))
    for i, (lat, lon) in enumerate(_pairs(95, shift=23)):
        dms_id = f"dms-doc-{i}"
        index.register("syn", dms_id, title="registro",
                       body=f"coordenadas {_dms_text(lat, lon)}")
        arms["decimal_query"].append(
            (f"coordenadas {_dec_text(lat, lon)}", dms_id))
        if i % 2 == 0:
            arms["correct"].append(
                (f"coordenadas {_dms_text(lat, lon)}", dms_id))
    arms["nonsense"] = [
        (f"coordenadas {70 + i}°10'20\"N "
         f"{160 + i}°20'30\"L", None) for i in range(10)]
    arms["guard"] = [(q, None) for q in GUARD_QUERIES]
    return index, arms


def run_gate() -> dict[str, Any]:
    index, arms = build_fixture()
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, cases in arms.items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_coordinate_equivalence(
                index, query, limit=10)
            if arm in ("dms_query", "decimal_query"):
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
        if arm in ("dms_query", "decimal_query", "correct"):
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
            for a in ("dms_query", "decimal_query"))
        and all(report[a]["identical"] == report[a]["n"]
                for a in ("correct", "nonsense", "guard"))
        and report["rescue_p95_ms"] < 80)
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(run_gate(), indent=2))
