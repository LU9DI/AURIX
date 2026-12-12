"""min_score sweep on the held-out PT set (false positives were 15/15).

Reuses the frozen 15 held-out PT cases + 5 negatives from
run_realistic_pt_heldout.py unchanged (no dictionary edit, no new queries).
Sweeps min_score over a fixed grid for the two PT->EN configs that matter
(lexical+expansion and static 0.65+expansion, the best held-out R@3).
Pre-registered: no default changes in this round; this only measures what a
cutoff buys (fewer false positives) and costs (lost hits). Note: sweeping on
this set spends it as a pure held-out for cutoff choice -- a future default
would need fresh PT queries to confirm.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from run_real import corpus
from run_realistic_pt_heldout import CASES, NEGATIVE

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder

THRESHOLDS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", default=os.environ.get("AURIX_STATIC_MODEL_DIR"))
    args = parser.parse_args()
    if not args.model_dir:
        raise SystemExit("pass --model-dir or set AURIX_STATIC_MODEL_DIR (no download)")
    model_dir = Path(args.model_dir)
    static = StaticEmbedder(model_dir)
    records = corpus()
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-pt-cutoff-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = [store.add("bench", content) for _, content in records]
        cases = []
        for anchor, query in CASES:
            hits = [i for i, (_, c) in enumerate(records) if anchor in c]
            if len(hits) != 1:
                raise SystemExit(f"anchor {anchor!r}: {len(hits)} hits, want 1")
            cases.append({"query": query, "relevant": [ids[hits[0]]],
                          "anchor": anchor})

        def make_search(embedder, threshold):
            def search(query: str, k: int) -> list[int]:
                return [r["id"] for r in retrieve_memories(
                    store, query, scope="bench", limit=k, candidate_limit=500,
                    embedder=embedder, lexical_weight=0.65,
                    min_score=threshold, pt_en_expansion=True)]
            return search

        results: dict[str, object] = {}
        for label, embedder in [("lexical_pt_en", None),
                                ("static_weight0.65_pt_en", static)]:
            for threshold in THRESHOLDS:
                search = make_search(embedder, threshold)
                entry = evaluate_retrieval(search, cases, k=3)
                returned = [len(search(q, 3)) for q in NEGATIVE]
                entry["negative"] = {"queries": len(NEGATIVE),
                                     "returned_per_query": returned,
                                     "false_positives_total": sum(returned)}
                name = f"{label}_min{threshold:.1f}"
                results[name] = entry
                print(f"{name}: R@3={entry['recall_at_k']:.3f} "
                      f"MRR={entry['mrr']:.3f} negative_fp={sum(returned)}/15")
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim EN paragraphs, frozen 15 held-out PT "
            "cases + 5 PT negatives reused unchanged, k=3, "
            "candidate_limit=500, PT->EN expansion on, min_score sweep "
            f"{THRESHOLDS} for lexical and static weight 0.65; no default "
            "change; sweeping spends this set as pure held-out for cutoff"
        ),
        "corpus_records": len(records),
        "model_files": {
            name: {"sha256": _sha256(model_dir / name),
                   "bytes": (model_dir / name).stat().st_size}
            for name in ("model.safetensors", "tokenizer.json")
        },
        "cases": [{"anchor": c["anchor"], "query": c["query"]} for c in cases],
        "negative_queries": NEGATIVE,
        "results": results,
    }
    out = Path(__file__).with_name("results-realistic-pt-cutoff-2026-12-12.json")
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
