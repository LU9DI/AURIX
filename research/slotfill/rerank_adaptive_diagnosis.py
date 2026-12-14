"""Cycle 1: why re-rank helps @25 and fails @50/100; adaptive head cap.

Diagnosis hypothesis (fixed before running, 2026-12-13): round-robin
dilutes candidates whose correct instance sits shallow in a high band
(default-early) by promoting deep low bands, while it helps when the
correct candidate is shallow in a low band (default-late). Net effect
measured before: gain only inside the tight budget window (@25 OOS),
harm/no-gain at @50/@100 and on history n=24 (depth2 mean 161.33 vs
160.08, @25 4 vs 5, @50 6 vs 7, @100 11=11).

Adaptive strategy (opt-in, mechanism-derived, no per-instance tuning):
depth_cap=2 + head_cap=25 -- re-rank decides only the first 25
positions (the only budget with measured gain), the rest of the pool
returns to default order, bounding dilution past the window.

Gate (primary arm adaptive vs default, history n=24, pool100, budget300,
continuation past pool, exact pool labels as in rerank_depth_heldout):
PASSOU iff ALL of capped-mean < default, verified@25 > default,
verified@50 >= default, verified@100 >= default. Any miss = FALHOU.
Disclosure: this pool was already used to measure depth2 (aggregate
failure motivated the mechanism); head_cap=25 is the a-priori tight
budget, not fitted per instance, but confirmation still needs a fresh
held-out pool. Exploratory rows (pool50 depth2, depth1+head25): no
selection from this pool. Default ordering untouched either way.
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import pathlib
import sys
from datetime import UTC, datetime

POOL, BUDGET, CENSORED, HEAD = 100, 300, 301, 25
THRESHOLDS = {"primary": "depth_cap=2+head_cap=25", "pool": POOL,
              "budget": BUDGET, "gate": "mean<default AND @25>default "
              "AND @50>=default AND @100>=default",
              "fixed_before_running": "2026-12-13"}


def _load(name):
    path = pathlib.Path(__file__).parent / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod
    spec.loader.exec_module(mod)
    return mod


def arm_pos(scores, labels, default_pos, **kw):
    from aurix.evaluation.experimental_rerank import score_band_rerank
    order = score_band_rerank(list(range(len(scores))),
                              lambda i: scores[i], **kw)
    for pos, idx in enumerate(order, 1):
        if labels[idx]:
            return pos
    return default_pos if default_pos and default_pos > len(scores) else CENSORED


def _run(job):
    instance, excluded = job
    from aurix.evaluation import slotfill
    from aurix.evaluation.slotfill import corpus_from_workspace
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(
        root, limit=50,
        exclude=["aurix/evaluation/slotfill.py",
                 "aurix/evaluation/experimental_rerank.py", *excluded])
    labels, original = [], slotfill._run_oracle

    def labeling(inst, source, timeout):
        ok = original(inst, source, timeout)
        labels.append(ok)
        return ok if len(labels) > POOL else False

    slotfill._run_oracle = labeling
    try:
        result = slotfill.propose_slotfill_repair(
            instance, corpus, confirm=True, max_candidates=BUDGET)
    finally:
        slotfill._run_oracle = original
    records = result["candidate_records"]
    scores = [r["score"] for r in records[:POOL]]
    pool_labels = labels[:POOL]
    default_pos = next((i + 1 for i, ok in enumerate(labels) if ok), None)
    bands = sorted(set(scores), reverse=True)
    correct = next((i for i, ok in enumerate(pool_labels) if ok), None)
    band_info = None
    if correct is not None:
        band_info = {"n_bands": len(bands),
                     "correct_band_rank": bands.index(scores[correct]) + 1,
                     "correct_depth_in_band":
                         scores[:correct + 1].count(scores[correct])}
    return {"instance_id": instance.instance_id, "band": band_info,
            "positions": {
                "default": default_pos or CENSORED,
                "depth2": arm_pos(scores, pool_labels, default_pos, depth_cap=2),
                "adaptive": arm_pos(scores, pool_labels, default_pos,
                                    depth_cap=2, head_cap=HEAD),
                "pool50_depth2": arm_pos(scores[:50], pool_labels[:50],
                                         default_pos, depth_cap=2)
                if not (default_pos and 50 < default_pos <= POOL)
                else default_pos,
                "depth1_head25": arm_pos(scores, pool_labels, default_pos,
                                         depth_cap=1, head_cap=HEAD)}}


def summarize(pos):
    return {"n": len(pos), "capped_mean": sum(pos) / len(pos),
            **{f"verified_at_{b}": sum(p <= b for p in pos)
               for b in (25, 50, 100, 300)}}


def main():
    history = _load("run_history.py")
    jobs = [(i, [t] if isinstance(t, str) else list(t))
            for i, t in history.INSTANCES]
    # Checkpoint/resume (protocol unchanged): rows append as they finish.
    ckpt = pathlib.Path(__file__).parent / ".adaptive-checkpoint.jsonl"
    done = {}
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["instance_id"]] = row
    todo = [j for j in jobs if j[0].instance_id not in done]
    print(f"resume: {len(done)} done, {len(todo)} todo", flush=True)
    with multiprocessing.get_context("fork").Pool(8) as w, \
            ckpt.open("a", encoding="utf-8") as fh:
        for row in w.imap_unordered(_run, todo):
            done[row["instance_id"]] = row
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print("done", row["instance_id"], len(done), flush=True)
    rows = sorted(done.values(), key=lambda r: r["instance_id"])
    arms = list(rows[0]["positions"])
    summaries = {a: summarize([r["positions"][a] for r in rows]) for a in arms}
    d, a = summaries["default"], summaries["adaptive"]
    verdict = "PASSOU" if (a["capped_mean"] < d["capped_mean"]
                           and a["verified_at_25"] > d["verified_at_25"]
                           and a["verified_at_50"] >= d["verified_at_50"]
                           and a["verified_at_100"] >= d["verified_at_100"]) \
        else "FALHOU"
    buckets = {}
    for lo, hi in [(1, 25), (26, 50), (51, 100), (101, 301)]:
        sel = [r for r in rows if lo <= r["positions"]["default"] <= hi]
        if sel:
            buckets[f"default_{lo}_{hi}"] = {
                "n": len(sel),
                "mean_delta_depth2": sum(r["positions"]["depth2"]
                                         - r["positions"]["default"]
                                         for r in sel) / len(sel),
                "mean_delta_adaptive": sum(r["positions"]["adaptive"]
                                           - r["positions"]["default"]
                                           for r in sel) / len(sel),
                "wins_depth2": sum(r["positions"]["depth2"]
                                   < r["positions"]["default"] for r in sel),
                "losses_depth2": sum(r["positions"]["depth2"]
                                     > r["positions"]["default"] for r in sel)}
    report = {"experiment": "rerank-adaptive-head-cap-diagnosis",
              "generated_at": datetime.now(UTC).isoformat(),
              "thresholds": THRESHOLDS, "rows": rows,
              "summaries": summaries, "diagnosis_buckets": buckets,
              "verdict_adaptive": verdict,
              "limit": "history pool reused (aggregate depth2 failure "
                       "motivated mechanism); fresh pool needed to confirm"}
    out = pathlib.Path(__file__).parent / \
        "results-rerank-adaptive-2026-12-13.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summaries), json.dumps(buckets), verdict)


if __name__ == "__main__":
    main()
