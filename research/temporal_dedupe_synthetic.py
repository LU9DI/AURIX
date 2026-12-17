"""Synthetic offline experiment: temporal dedupe vs default search.

Pre-registered before first run (2026-12-16, gate fixed here):
PASS iff, over seeds 0..19 x 25 topics,
  1. mean unique-relevant recall@10 (dedupe="temporal")
     >= mean baseline recall@10 + 0.15;
  2. duplicate-copy slots in dedupe top-10 == 0;
  3. false collapses (a distinct document suppressed) == 0;
  4. representative is the newest copy in 100% of copy groups;
  5. explicit dedupe="none" == default search, every query.
Harm arm reported, not gated: copy-recall@10 counting every copy
as separately relevant (the qrels convention under which dedupe
must lose) -- the tradeoff a real-corpus gate has to judge.

Corpus is planted/synthetic: per topic one canonical document
re-ingested 0..9 times over time (rotating sources, some
case/accent variants), 9 distinct relevant documents ranked below
the copies by construction, distractors matching one query term.
This proves the mechanism and its bounds only; it is NOT evidence
about any real corpus and reuses no BEIR set (NFCorpus/FiQA/
ArguAna untouched). Fully offline, deterministic, stdlib only.

Run: PYTHONPATH=. python3 research/temporal_dedupe_synthetic.py
"""
from __future__ import annotations

import json
import random
import statistics
import time

from aurix.content_index import ContentIndex

SEEDS = range(20)
TOPICS = 25
DISTINCT_PER_TOPIC = 9
LIMIT = 10


def build(seed: int):
    rng = random.Random(seed)
    idx = ContentIndex()
    truth = {}
    pending_copies = []
    for t in range(TOPICS):
        q = f"topic{t} alpha{t}"
        canonical = (f"src{t % 4}", f"t{t}-canon")
        idx.register(canonical[0], canonical[1],
                     title=f"Topic{t} Alpha{t} report",
                     body=f"topic{t} alpha{t} canonical findings {t}")
        copies = [canonical]
        for c in range(rng.randint(0, 9)):
            pending_copies.append((t, c))
        distinct = []
        for d in range(DISTINCT_PER_TOPIC):
            doc_id = f"t{t}-distinct{d}"
            idx.register("distinct", doc_id,
                         title=f"Topic{t} note {d}",
                         body=f"topic{t} alpha{t} distinct{d} "
                              f"evidence{d} topic{t}")
            distinct.append(("distinct", doc_id))
        for x in range(3):
            idx.register("noise", f"t{t}-noise{x}",
                         title=f"Topic{t} unrelated {x}",
                         body=f"topic{t} other{x} filler")
        truth[t] = {"query": q, "copies": copies,
                    "distinct": distinct}
    # Temporal re-ingestion: copies arrive later, interleaved.
    rng.shuffle(pending_copies)
    for t, c in pending_copies:
        source = f"mirror{(t + c) % 5}"
        doc_id = f"t{t}-copy{c}"
        title = (f"TOPIC{t} ALPHA{t} REPORT" if c % 3 == 0
                 else f"Topic{t} Alpha{t} report")
        idx.register(source, doc_id, title=title,
                     body=f"topic{t} alpha{t} canonical findings {t}")
        truth[t]["copies"].append((source, doc_id))
    return idx, truth


def run() -> dict:
    base_recall, dedupe_recall = [], []
    base_copy_recall, dedupe_copy_recall = [], []
    duplicate_slots = false_collapses = 0
    newest_ok = newest_total = 0
    default_same = True
    lat_base, lat_dedupe = [], []
    for seed in SEEDS:
        idx, truth = build(seed)
        for t in range(TOPICS):
            info = truth[t]
            copies = {f"{s}/{i}" for s, i in info["copies"]}
            distinct = {f"{s}/{i}" for s, i in info["distinct"]}
            unique_relevant = distinct | {next(iter(copies))}
            all_relevant = distinct | copies
            start = time.perf_counter()
            base = idx.search(info["query"], limit=LIMIT)
            lat_base.append(time.perf_counter() - start)
            start = time.perf_counter()
            ded = idx.search(info["query"], limit=LIMIT,
                             dedupe="temporal")
            lat_dedupe.append(time.perf_counter() - start)
            default_same &= (
                idx.search(info["query"], limit=LIMIT,
                           dedupe="none") == base)
            base_ids = [f"{h['source']}/{h['id']}" for h in base]
            ded_ids = [f"{h['source']}/{h['id']}" for h in ded]
            # Unique recall: any copy satisfies the canonical slot.
            def unique_hits(ids):
                hits = len(set(ids) & distinct)
                return hits + (1 if set(ids) & copies else 0)
            base_recall.append(
                unique_hits(base_ids) / len(unique_relevant))
            dedupe_recall.append(
                unique_hits(ded_ids) / len(unique_relevant))
            base_copy_recall.append(
                len(set(base_ids) & all_relevant) / len(all_relevant))
            dedupe_copy_recall.append(
                len(set(ded_ids) & all_relevant) / len(all_relevant))
            duplicate_slots += max(
                0, len([i for i in ded_ids if i in copies]) - 1)
            for hit in ded:
                suppressed = set(hit["suppressed_ids"])
                false_collapses += len(suppressed & distinct)
                if suppressed:
                    newest_total += 1
                    newest_ok += (
                        f"{hit['source']}/{hit['id']}"
                        == f"{info['copies'][-1][0]}/"
                           f"{info['copies'][-1][1]}")
    result = {
        "seeds": len(list(SEEDS)), "topics_per_seed": TOPICS,
        "queries": len(base_recall), "limit": LIMIT,
        "unique_recall_at_10": {
            "baseline": round(statistics.mean(base_recall), 4),
            "temporal_dedupe": round(
                statistics.mean(dedupe_recall), 4)},
        "copy_recall_at_10_harm_arm": {
            "baseline": round(statistics.mean(base_copy_recall), 4),
            "temporal_dedupe": round(
                statistics.mean(dedupe_copy_recall), 4)},
        "duplicate_slots_in_dedupe_top10": duplicate_slots,
        "false_collapses": false_collapses,
        "representative_newest": f"{newest_ok}/{newest_total}",
        "default_equals_explicit_none": default_same,
        "median_latency_ms": {
            "baseline": round(statistics.median(lat_base) * 1000, 3),
            "temporal_dedupe": round(
                statistics.median(lat_dedupe) * 1000, 3)},
    }
    result["gate_pass"] = bool(
        result["unique_recall_at_10"]["temporal_dedupe"]
        >= result["unique_recall_at_10"]["baseline"] + 0.15
        and duplicate_slots == 0
        and false_collapses == 0
        and newest_ok == newest_total and newest_total > 0
        and default_same)
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
