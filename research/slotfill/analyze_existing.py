"""Measure spectrum-fallback headroom on existing slotfill logs.

Pre-registered: the fallback hypothesis FAILS if spectrum-empty held-out
rows verify at a rate >= spectrum-nonempty rows (no headroom), or if the
logs already carry per-candidate scores/correct/cost (then the offline
rerank evaluator, not this analysis, is the right instrument).
Descriptive only: rows repeat instances across rounds, so unique-instance
counts are reported alongside row counts; nothing here adopts a change.
"""
from __future__ import annotations

import glob
import json
import pathlib
import statistics


def analyze(rows):
    def bucket(sel):
        s = [r for r in rows if sel(r)]
        return {
            "rows": len(s),
            "unique_instances": len({r["instance_id"] for r in s}),
            "verified": sum(r["status"] == "verified_proposal" for r in s),
            "budget_exhausted": sum(r["status"] == "budget_exhausted" for r in s),
            "mean_candidates_tried": (
                statistics.mean([r["candidates_tried"] for r in s]) if s else None
            ),
        }

    empty = bucket(lambda r: r.get("spectrum_failing_tests") == 0)
    nonempty = bucket(lambda r: (r.get("spectrum_failing_tests") or 0) > 0)
    rerank_fields = {"scores", "correct", "cost", "candidate_records"}
    empty_rate = empty["verified"] / empty["rows"] if empty["rows"] else 0
    nonempty_rate = nonempty["verified"] / nonempty["rows"] if nonempty["rows"] else 0
    return {
        "rows": len(rows),
        "unique_instances": len({r["instance_id"] for r in rows}),
        "spectrum_empty": empty,
        "spectrum_nonempty": nonempty,
        "rows_with_rerank_fields": sum(bool(rerank_fields & r.keys()) for r in rows),
        "fallback_headroom": bool(empty["rows"] and empty_rate < nonempty_rate),
    }


def load(pattern):
    rows = []
    for f in sorted(glob.glob(pattern)):
        rows += json.loads(pathlib.Path(f).read_text()).get("results", [])
    return rows


if __name__ == "__main__":
    here = pathlib.Path(__file__).parent
    out = {
        "heldout": analyze(load(str(here / "results-heldout*.json"))),
        "all": analyze(load(str(here / "results-*.json"))),
    }
    print(json.dumps(out, indent=2))
