#!/usr/bin/env python3
"""RRF BM25+e5 dev harness. No downloads, no sealed lot.

Input JSONL per dataset, one query per line:
{"qid":"...","relevant":["doc1"],"bm25":["doc2"],"e5":["doc1"],"absent":false}
For absent queries relevant=[] and absent=true; rankings should already apply
the production abstention threshold (empty ranking = abstained).
"""

import argparse
import hashlib
import json
import random
import statistics
import sys
from pathlib import Path


def load(path):
    rows = []
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        r = json.loads(line)
        for k in ("qid", "relevant", "bm25", "e5"):
            if k not in r:
                raise ValueError(f"{path}:{i} missing {k}")
        r.setdefault("absent", not r["relevant"])
        rows.append(r)
    if not rows:
        raise ValueError(f"{path}: empty")
    return rows


CANDIDATE_W_E5 = 0.8
CANDIDATE_K = 60
RESULTADOS_SHA256 = "1b6e2e3dad41a027263492582b18b0a15e8ccd736827d282ac36d0a3a9262b43"
ABSENT_STATES = ("PASS", "FAIL", "NOT_EVALUATED", "ERROR")


def is_cross_lingual(row):
    q = row.get("qlang") or row.get("query_lang")
    c = row.get("corpus_lang") or row.get("doc_lang")
    if q and c:
        return q != c
    return bool(row.get("cross_lingual"))


def route_weight(row, base_w=0.5, cross_w=CANDIDATE_W_E5):
    return cross_w if is_cross_lingual(row) else base_w


def fused_scores(row, w_e5, k=CANDIDATE_K):
    score = {}
    for rank, doc in enumerate(row["bm25"], 1):
        score[doc] = score.get(doc, 0) + (1 - w_e5) / (k + rank)
    for rank, doc in enumerate(row["e5"], 1):
        score[doc] = score.get(doc, 0) + w_e5 / (k + rank)
    return score


def rrf(row, w_e5, k=CANDIDATE_K):
    return [d for d, _ in sorted(fused_scores(row, w_e5, k).items(), key=lambda x: (-x[1], x[0]))]


def _top_score(row, key):
    v = row.get(key)
    if isinstance(v, dict):
        return max(v.values(), default=0.0)
    if isinstance(v, (list, tuple)):
        return float(v[0]) if v else 0.0
    return None


def confidence(row, w_e5, k=CANDIDATE_K):
    # Prefer explicit model scores (e5 cosine / bm25 normalized by caller);
    # fallback: normalized fused top score in [0,1].
    e = _top_score(row, "e5_scores")
    b = _top_score(row, "bm25_scores")
    if e is not None or b is not None:
        num = w_e5 * (e or 0.0) + (1 - w_e5) * (b or 0.0)
        den = (w_e5 if e is not None else 0) + ((1 - w_e5) if b is not None else 0)
        return num / den if den else 0.0
    sc = fused_scores(row, w_e5, k)
    return (max(sc.values()) * (k + 1)) if sc else 0.0


def routed_rrf(row, base_w=0.5, tau=0.0, k=CANDIDATE_K, cross_w=CANDIDATE_W_E5):
    w = route_weight(row, base_w, cross_w)
    if confidence(row, w, k) < tau:
        return []  # abstain
    return rrf(row, w, k)


def hit(ranking, relevant, cut):
    return float(bool(set(ranking[:cut]) & set(relevant)))


def rr(ranking, relevant):
    rel = set(relevant)
    for i, d in enumerate(ranking, 1):
        if d in rel:
            return 1 / i
    return 0.0


def metrics(rows, method, cut, w=0.5, tau=0.0, routed=False):
    present = [r for r in rows if not r["absent"]]
    absent = [r for r in rows if r["absent"]]

    def rank(r):
        if method in ("bm25", "e5"):
            return r[method]
        return routed_rrf(r, w, tau) if routed else (rrf(r, w) if confidence(r, w) >= tau else [])

    return {
        "n": len(rows),
        "n_present": len(present),
        "n_absent": len(absent),
        f"hit@{cut}": statistics.fmean(hit(rank(r), r["relevant"], cut) for r in present)
        if present
        else None,
        f"hits@{cut}": int(sum(hit(rank(r), r["relevant"], cut) for r in present)),
        "mrr": statistics.fmean(rr(rank(r), r["relevant"]) for r in present) if present else None,
        # absent regression: fraction of absent queries returning anything in top-cut
        f"absent_return@{cut}": statistics.fmean(float(bool(rank(r)[:cut])) for r in absent)
        if absent
        else None,
    }


def paired_ci(rows, cut, w, seed=20261226, iters=10000):
    present = [r for r in rows if not r["absent"]]
    deltas = [
        hit(rrf(r, w), r["relevant"], cut) - hit(r["bm25"], r["relevant"], cut) for r in present
    ]
    if not deltas:
        return None
    rng = random.Random(seed)
    boots = []
    for _ in range(iters):
        boots.append(statistics.fmean(rng.choice(deltas) for _ in deltas))
    boots.sort()
    return {
        "delta_hit": statistics.fmean(deltas),
        "ci95": [boots[int(0.025 * iters)], boots[int(0.975 * iters) - 1]],
        "n": len(deltas),
    }


def tune(rows, cut):
    grid = [i / 20 for i in range(21)]
    scored = []
    for w in grid:
        m = metrics(rows, "rrf", cut, w)
        b = metrics(rows, "bm25", cut)
        absent_pen = (
            0
            if m[f"absent_return@{cut}"] is None
            else max(0, m[f"absent_return@{cut}"] - (b[f"absent_return@{cut}"] or 0))
        )
        scored.append((m[f"hit@{cut}"] - absent_pen, m["mrr"], -absent_pen, w, m))
    return max(scored)[3]


def errors(rows, cut, w):
    out = {
        "both_hit": [],
        "bm25_only": [],
        "e5_only": [],
        "neither": [],
        "rrf_lost_bm25": [],
        "rrf_gained": [],
    }
    for r in rows:
        if r["absent"]:
            continue
        b = hit(r["bm25"], r["relevant"], cut)
        e = hit(r["e5"], r["relevant"], cut)
        f = hit(rrf(r, w), r["relevant"], cut)
        out["both_hit" if b and e else "bm25_only" if b else "e5_only" if e else "neither"].append(
            r["qid"]
        )
        if b and not f:
            out["rrf_lost_bm25"].append(r["qid"])
        if f and not b:
            out["rrf_gained"].append(r["qid"])
    return {k: {"n": len(v), "qids": v} for k, v in out.items()}


def evaluate(name, rows, cut, w):
    return {
        "dataset": name,
        "cut": cut,
        "w_e5": w,
        "bm25": metrics(rows, "bm25", cut),
        "e5": metrics(rows, "e5", cut),
        "rrf": metrics(rows, "rrf", cut, w),
        "rrf_vs_bm25": paired_ci(rows, cut, w),
        "errors": errors(rows, cut, w),
    }


def tune_threshold(rows, cut, w=0.5, routed=True):
    # Sweep tau on tune set only; objective present hit - absent return.
    confs = sorted({0.0} | {confidence(r, route_weight(r, w) if routed else w) for r in rows})
    best = (-1e9, 0.0)
    taus = [0.0] + [(a + b) / 2 for a, b in zip(confs, confs[1:])] + [confs[-1] + 1e-9]
    for tau in taus:
        m = metrics(rows, "rrf", cut, w, tau, routed)
        obj = (m[f"hit@{cut}"] or 0) - (m[f"absent_return@{cut}"] or 0)
        if obj > best[0]:
            best = (obj, tau)
    return best[1]


def candidate_dev(rows, cut, tau=0.0):
    # Frozen dev candidate: cross-lingual w_e5=0.8,k=60; same-lang base 0.5.
    return {
        "candidate": {"w_e5_cross": CANDIDATE_W_E5, "k": CANDIDATE_K, "tau": tau, "routed": True},
        "metrics": metrics(rows, "rrf", cut, 0.5, tau, True),
        "cross_n": sum(is_cross_lingual(r) for r in rows),
    }


def abstention_metrics(rows, cut, tau, w=0.5):
    abstained = [r for r in rows if not routed_rrf(r, w, tau)[:cut]]
    absent = [r for r in rows if r["absent"]]
    tp = sum(1 for r in abstained if r["absent"])
    crit = sum(1 for r in absent if set(routed_rrf(r, w, tau)[:cut]) & set(r.get("critical", [])))
    return {
        "precision": tp / len(abstained) if abstained else None,
        "detection": tp / len(absent) if absent else None,
        "critical_fabricated": crit,
        "n_abstained": len(abstained),
        "n_absent": len(absent),
    }


def routing_metrics(rows, cut, tau=0.0):
    labeled = [r for r in rows if "cross_lingual" in r]
    acc = (
        (sum(is_cross_lingual(r) == bool(r["cross_lingual"]) for r in labeled) / len(labeled))
        if labeled
        else None
    )
    routed = metrics(rows, "rrf", cut, 0.5, tau, True)[f"hit@{cut}"] or 0
    unrouted = metrics(rows, "rrf", cut, CANDIDATE_W_E5, tau, False)[f"hit@{cut}"] or 0
    return {
        "accuracy": acc,
        "n_labeled": len(labeled),
        "hit_routed": routed,
        "hit_unrouted_w08": unrouted,
        "loss_pp": (unrouted - routed) * 100,
    }


def absent_state(v, limit=0.02):
    """Estado explicito absent: PASS/FAIL/NOT_EVALUATED/ERROR.

    NOT_EVALUATED = conjunto absent ausente/insuficiente (None ou n=0);
    ERROR = estrutura/valores invalidos. So PASS autoriza freeze.
    """
    try:
        cut = v["cut"]
        rrf_v = v["rrf"][f"absent_return@{cut}"]
        bm25_v = v["bm25"][f"absent_return@{cut}"]
        n_absent = v["rrf"].get("n_absent", v["bm25"].get("n_absent"))
    except (KeyError, TypeError, AttributeError) as e:
        return {"status": "ERROR", "reason": f"estrutura invalida: {e}"}
    if rrf_v is None or bm25_v is None or n_absent == 0:
        return {"status": "NOT_EVALUATED", "reason": "absent ausente/insuficiente"}
    if not all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in (rrf_v, bm25_v)):
        return {"status": "ERROR", "reason": "absent_return fora de [0,1]"}
    ok = rrf_v <= bm25_v + limit
    return {
        "status": "PASS" if ok else "FAIL",
        "rrf_absent_return": rrf_v,
        "bm25_absent_return": bm25_v,
        "limit_pp": limit * 100,
    }


def verify_provenance(resultados=None, report=None, expected=RESULTADOS_SHA256):
    """Freeze exige artefato canonico integro e relatorio vinculado ao hash."""
    here = Path(__file__).parent
    resultados = Path(resultados) if resultados else here / "resultados.json"
    report = Path(report) if report else here / "README.md"
    try:
        digest = hashlib.sha256(resultados.read_bytes()).hexdigest()
        linked = expected in report.read_text()
    except OSError as e:
        return {"status": "ERROR", "reason": str(e), "sha256": None, "report_linked": False}
    ok = digest == expected and linked
    return {
        "status": "PASS" if ok else "FAIL",
        "sha256": digest,
        "expected_sha256": expected,
        "report_linked": linked,
    }


def gpt_gate(rows, cut, tau):
    # Absent first: routing only judged if abstention passes.
    a = abstention_metrics(rows, cut, tau)
    if not a["n_absent"]:
        return {
            "status": "NOT_EVALUATED",
            "absent_state": "NOT_EVALUATED",
            "absent": a,
            "routing": None,
            "rule": "sem conjunto absent: NOT_EVALUATED nunca autoriza freeze/roteamento",
        }
    absent_pass = (
        (a["precision"] or 0) >= 0.95
        and (a["detection"] or 0) >= 0.90
        and a["critical_fabricated"] == 0
    )
    if not absent_pass:
        return {
            "status": "FAIL_ABSENT",
            "absent_state": "FAIL",
            "absent": a,
            "routing": None,
            "rule": "precisao>=95 detecao>=90 zero fabricada critica; roteamento depois",
        }
    r = routing_metrics(rows, cut, tau)
    routing_pass = (r["accuracy"] or 0) >= 0.95 and r["loss_pp"] <= 2.0
    return {
        "status": "PASS" if routing_pass else "FAIL_ROUTING",
        "absent_state": "PASS",
        "absent": a,
        "routing": r,
        "rule": "roteamento>=95 sem perda>2pp vs w0.8 nao roteado",
    }


def freeze_decision(vals, provenance=None):
    # Fail-closed: so absent PASS (nunca NOT_EVALUATED/FAIL/ERROR), IC95
    # inferior >0 e, se informada, proveniencia integra autorizam freeze.
    try:
        consistent = all(
            v["rrf_vs_bm25"]
            and v["rrf_vs_bm25"]["delta_hit"] > 0
            and v["rrf_vs_bm25"]["ci95"][0] > 0
            for v in vals
        )
    except (KeyError, TypeError, IndexError):
        return False
    absent_ok = bool(vals) and all(absent_state(v)["status"] == "PASS" for v in vals)
    prov_ok = provenance is None or provenance.get("status") == "PASS"
    return bool(consistent and absent_ok and prov_ok)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quati")
    ap.add_argument("--belebele")
    ap.add_argument("--quati-cut", type=int, default=3)
    ap.add_argument("--belebele-cut", type=int, default=10)
    ap.add_argument("--out", default="resultados-rrf-dev.json")
    a = ap.parse_args()
    missing = [
        n
        for n, p in (("quati", a.quati), ("belebele", a.belebele))
        if not p or not Path(p).exists()
    ]
    if missing:
        print(
            json.dumps(
                {
                    "status": "TRAVA_DADOS_AUSENTES",
                    "missing": missing,
                    "needed": "rankings JSONL bm25/e5 por query; nenhum download executado",
                },
                ensure_ascii=False,
            )
        )
        return 2
    q, b = load(a.quati), load(a.belebele)
    w_q = tune(q, a.quati_cut)
    w_b = tune(b, a.belebele_cut)
    # explicit cross-validation: tune on one, validate on the other, both ways
    result = {
        "status": "DEV_SEM_LOTE_SELADO",
        "split_rule": "peso ajustado num conjunto e validado no outro, nos dois sentidos",
        "tune_quati_validate_belebele": {
            "w_e5": w_q,
            "validation": evaluate("belebele", b, a.belebele_cut, w_q),
        },
        "tune_belebele_validate_quati": {
            "w_e5": w_b,
            "validation": evaluate("quati", q, a.quati_cut, w_b),
        },
        "in_sample": {
            "quati": evaluate("quati", q, a.quati_cut, w_q),
            "belebele": evaluate("belebele", b, a.belebele_cut, w_b),
        },
    }
    vals = [
        result["tune_quati_validate_belebele"]["validation"],
        result["tune_belebele_validate_quati"]["validation"],
    ]
    result["candidate_dev_w08_k60"] = {
        "tune_quati_validate_belebele": candidate_dev(
            b, a.belebele_cut, tune_threshold(q, a.quati_cut)
        ),
        "tune_belebele_validate_quati": candidate_dev(
            q, a.quati_cut, tune_threshold(b, a.belebele_cut)
        ),
    }
    result["gpt_gate_absent_first"] = {
        "tune_quati_validate_belebele": gpt_gate(b, a.belebele_cut, tune_threshold(q, a.quati_cut)),
        "tune_belebele_validate_quati": gpt_gate(q, a.quati_cut, tune_threshold(b, a.belebele_cut)),
    }
    result["absent_states"] = [absent_state(v) for v in vals]
    result["provenance"] = verify_provenance()
    result["freeze_candidate"] = freeze_decision(vals, result["provenance"])
    result["freeze_rule"] = (
        "ganho RRF>BM25 com IC95 inferior>0 nos dois sentidos, absent PASS "
        "(NOT_EVALUATED/FAIL/ERROR nunca congela) e proveniencia resultados.json integra"
    )
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
