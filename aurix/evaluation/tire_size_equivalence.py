"""Pre-registered synthetic tire size fixture.
Gate frozen BEFORE first execution
(docs/TIRE_SIZE_EQUIVALENCE.md, sha256
6497d1dd73109bc5b117b1262c6bea0d49d348e2a74a86542b8f09e897952cc5):
r/aro/plain/glued Recall@10 delta >= +0.50, sign p < 0.01,
no baseline-only, correct/nonsense/guard identical,
rescue p95 < 80 ms. Synthetic only; spent holdouts
untouched; tiny standalone index stands in for
ContentIndex (no clone in staging; pytest absent).
Promotion = real corpus + Lucas."""
from __future__ import annotations
import math, re, time, unicodedata
from collections import Counter
from typing import Any
from aurix.tire_size_equivalence import search_tire_size_equivalence
_TOKEN_RE=re.compile(r"[^\W_]+",re.UNICODE)
CONTEXTS=("pneu","pneus")
# (r form, aro form, plain form, glued-profile form)
_ROWS=(("175 65 r14","175 65 aro 14","175 65 14","175 65r14"),
       ("185 60 r15","185 60 aro 15","185 60 15","185 60r15"),
       ("195 55 r16","195 55 aro 16","195 55 16","195 55r16"),
       ("205 60 r16","205 60 aro 16","205 60 16","205 60r16"),
       ("215 65 r16","215 65 aro 16","215 65 16","215 65r16"),
       ("225 45 r17","225 45 aro 17","225 45 17","225 45r17"))
GUARD_QUERIES=(
 "175 65 r14","175 65 aro 14","175 65r14",       # no context
 "pneu 173 65 r14","pneu 175 63 r14",            # off-step, no snap
 "pneu 175 65 r25","pneu 175 65 r11",            # rim off-range
 "pneu 295 80 r22 5",                            # truck decimal
 "pneu 175 65 r14 185 60 r15",                   # two sizes
 "pneu 175 65 r14 moto","pneu 175 65 r14 bicicleta",
 "pneu 175 65 r14 caminhao","pneu 175 65 r14 trator",
 "pneu 175 65 r14 calibragem","pneu 175 65 r14 psi",
 "pneu 175 65 r14 82t",                          # load/speed suffix
 "pneu 175 65",                                  # no rim
 "pneu aro 14",                                  # no width/profile
 "pneu 90 90 18",                                # motorcycle size
 "roda 175 65 r14",                              # context must be pneu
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
    def pairs(qi,di): return [(_ROWS[i][qi],_ROWS[i][di],ctx) for i in range(6) for ctx in CONTEXTS]
    arms["r_query"]=_arm(pairs(0,1),"r")
    arms["aro_query"]=_arm(pairs(1,2),"aro")
    arms["plain_query"]=_arm(pairs(2,3),"plain")
    arms["glued_query"]=_arm(pairs(3,0),"glued")
    index=_base_index(); cases=[]
    for idx,((rf,_a,_p,_g),ctx) in enumerate([(r,c) for r in _ROWS for c in CONTEXTS]):
        doc_id=f"correct-doc-{idx}"
        index.register("syn",doc_id,title=ctx,body=f"{rf} {ctx} {ctx}")
        cases.append((f"{rf} {ctx}",doc_id))
    arms["correct"]=(index,cases)
    arms["nonsense"]=(_base_index(),[(f"175 65 r14 {c}",None) for c in CONTEXTS])
    arms["guard"]=(_base_index(),[(q,None) for q in GUARD_QUERIES])
    return arms
_RESCUE_ARMS=("r_query","aro_query","plain_query","glued_query")
def run_gate() -> dict[str, Any]:
    report: dict[str, Any] = {}
    latencies: list[float] = []
    for arm, (index, cases) in build_arms().items():
        base_hits = rescue_hits = only_base = identical = 0
        for query, target in cases:
            baseline = index.search(query, limit=10)
            start = time.perf_counter()
            rescued = search_tire_size_equivalence(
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
