"""Offline re-rank experiment on logged candidate_records (A/B result).

Thresholds fixed BEFORE running: PASSOU iff interleaving score bands
(round-robin across distinct scores, original order within band) vs logged
order, over arm-B instances with a correct candidate, improves mean
correct position by >=20% AND verified@50 gains >=1 instance. Fallback
itself already rejected; this only reorders logged candidates, no new
generation, default ordering untouched.
"""
from __future__ import annotations
import glob
import json
import pathlib


def rerank(records):
    bands = {}
    for r in records:
        bands.setdefault(r[1], []).append(r)
    queues = [bands[s] for s in sorted(bands, reverse=True)]
    out = []
    while any(queues):
        for q in queues:
            if q:
                out.append(q.pop(0))
    return out


def evaluate(data):
    rows = []
    for inst in data["arms"]["B"]:
        recs = inst["candidate_positions_scores"]
        if not any(r[2] for r in recs):
            continue
        new = rerank([list(r) for r in recs])
        rows.append(dict(instance_id=inst["instance_id"],
            old_pos=inst["correct_position"],
            new_pos=next(i + 1 for i, r in enumerate(new) if r[2])))
    old = sum(r["old_pos"] for r in rows) / len(rows)
    new = sum(r["new_pos"] for r in rows) / len(rows)
    gain50 = (sum(r["new_pos"] <= 50 for r in rows)
              - sum(r["old_pos"] <= 50 for r in rows))
    passed = new <= 0.8 * old and gain50 >= 1
    return dict(rows=rows, mean_old=old, mean_new=new, gain_at_50=gain50,
                verdict="PASSOU" if passed else "FALHOU")


if __name__ == "__main__":
    f = sorted(glob.glob(str(pathlib.Path(__file__).parent /
                 "results-ab-traceback-fallback-*.json")))[-1]
    r = evaluate(json.load(open(f)))
    out = pathlib.Path(__file__).parent / "results-rerank-score-bands.json"
    out.write_text(json.dumps(r, indent=2) + "\n")
    print(r)
