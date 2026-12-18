"""Pre-registered synthetic Wi-Fi generation fixture.
Gate frozen BEFORE first execution
(docs/WIFI_GENERATION_EQUIVALENCE.md, sha256
b9a25570c0403daf2e22b1a78d2ce500c93123a0c22ad4032a21321a08923ac4):
wifi/wifispaced/std/ieee Recall@10 delta >= +0.50,
sign p < 0.01, no baseline-only, correct/nonsense/
guard identical, rescue p95 < 80 ms. Synthetic only;
spent holdouts untouched; tiny standalone index stands
in for ContentIndex (no clone in staging; pytest
absent). Promotion = real corpus + Lucas.
"""
from __future__ import annotations
import math, re, time, unicodedata
from collections import Counter
from typing import Any
from aurix.wifi_generation_equivalence import search_wifi_generation_equivalence
_TOKEN_RE=re.compile(r"[^\W_]+",re.UNICODE)
CONTEXTS=("roteador","rede","internet")
# (wifi form, wi-fi form, std form, ieee form)
_ROWS=(("wifi 4","wi-fi 4","802.11n","ieee 802.11n"),
       ("wifi 5","wi-fi 5","802.11ac","ieee 802.11ac"),
       ("wifi 6","wi-fi 6","802.11ax","ieee 802.11ax"),
       ("wifi 7","wi-fi 7","802.11be","ieee 802.11be"))
GUARD_QUERIES=(
 "wifi 6","802.11ax",                       # no context
 "roteador wifi 3","roteador wifi 8",        # off-table gen
 "roteador wifi 6e",                         # 6E distinct
 "roteador 802.11g","roteador 802.11ad",
 "roteador 802.11ay","roteador 802.11ah",    # off-table std
 "roteador wifi",                            # no number
 "roteador ax",                              # bare suffix
 "roteador wifi seis",                       # spelled out
 "roteador wifi 6 802.11ax",                 # two forms
 "roteador wifi 6 wifi 7",                   # two generations
 "roteador wifi 6 bluetooth",
 "roteador wifi 6 ethernet",
 "roteador wifi 6 cabo",
 "roteador wifi 6 celular",
 "rede wifi 6 5g",                           # leftover digit
 "internet wifi 6 1000",                     # speed sense
 "roteador 802.11ax 6ghz",                   # 6E band sense
 "roteador wifi 6 ghz",
 "roteador wifi 6 velocidade",
 "roteador wifi 6 download",
 "internet wifi 6 plano",
)
def _tokens(text):
    folded="".join(c for c in unicodedata.normalize("NFKD",text) if not unicodedata.combining(c)).lower()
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
def _base_index():
    index=TinyIndex()
    for i in range(300):
        index.register("syn",f"filler-{i}",title=f"geral{i}",body=f"contexto geral item{i}")
    for ctx in CONTEXTS:
        for i in range(30):
            index.register("syn",f"repeater-{ctx}-{i}",title=f"{ctx} {ctx} {ctx} {ctx}",body=f"{ctx} registro geral")
    return index
def _arm(pairs,prefix):
    index=_base_index(); out=[]
    for idx,(qf,df,ctx) in enumerate(pairs):
        doc_id=f"{prefix}-doc-{idx}"
        index.register("syn",doc_id,title="registro",body=f"{df} {ctx} lote")
        out.append((f"{qf} {ctx}",doc_id))
    return index,out
def build_arms():
    arms={}
    def pairs(qi,di): return [(_ROWS[i][qi],_ROWS[i][di],ctx) for i in range(4) for ctx in CONTEXTS]
    arms["wifi_query"]=_arm(pairs(0,2),"wifi")
    arms["wifispaced_query"]=_arm(pairs(1,3),"wifispaced")
    arms["std_query"]=_arm(pairs(2,0),"std")
    arms["ieee_query"]=_arm(pairs(3,1),"ieee")
    index=_base_index(); cases=[]
    for idx,((wf,_s,_t,_i),ctx) in enumerate([(r,c) for r in _ROWS for c in CONTEXTS]):
        doc_id=f"correct-doc-{idx}"
        index.register("syn",doc_id,title=ctx,body=f"{wf} {ctx} {ctx}")
        cases.append((f"{wf} {ctx}",doc_id))
    arms["correct"]=(index,cases)
    arms["nonsense"]=(_base_index(),[(f"wifi 6 {c}",None) for c in CONTEXTS])
    arms["guard"]=(_base_index(),[(q,None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS=("wifi_query","wifispaced_query","std_query","ieee_query")
def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_wifi_generation_equivalence(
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
