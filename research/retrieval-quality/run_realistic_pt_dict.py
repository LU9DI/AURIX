"""PT queries + deterministic PT->EN expansion vs EN corpus (same protocol).

Follow-up to run_realistic_pt.py (2026-12-12): PT recall against EN records
measured 5/21 (best hybrid) vs 11/21 EN, with a multilingual static model as
the recorded next step. This round measures the zero-download interim first:
``pt_en_expansion=True`` (aurix.memory.pt_en -- hand-written dictionary of
common PT words + cognate suffix rules, no model/network/tokens) on the
identical protocol: same 131-paragraph corpus, same 21 anchors/PT queries,
k=3, candidate_limit=500, same pinned static model, same weight grid, same
5 PT negatives. Baseline configs are re-measured in the same tree as the
control and must reproduce the recorded PT numbers.

Honest limits: the dictionary is author-written general/software vocabulary,
not sampled from a corpus, and the author had seen the 21 queries in the
previous round -- so this is not a held-out estimate of expansion quality;
it only shows whether the mechanism closes the measured gap on this set.
Coverage on unseen PT phrasing will be lower. One relevant record per query.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from run_real import CASES, corpus
from run_realistic_pt import NEGATIVE, QUERIES

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder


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
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-pt-dict-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = [store.add("bench", content) for _, content in records]
        cases = []
        for anchor, _ in CASES:
            hits = [i for i, (_, c) in enumerate(records) if anchor in c]
            if len(hits) != 1:
                raise SystemExit(f"anchor {anchor!r}: {len(hits)} hits, want 1")
            cases.append({"query": QUERIES[anchor], "relevant": [ids[hits[0]]],
                          "anchor": anchor})

        def make_search(embedder=None, weight=0.65, expand=False):
            def search(query: str, k: int) -> list[int]:
                return [r["id"] for r in retrieve_memories(
                    store, query, scope="bench", limit=k, candidate_limit=500,
                    embedder=embedder, lexical_weight=weight,
                    pt_en_expansion=expand)]
            return search

        configs = {
            "lexical": make_search(),
            "lexical_pt_en": make_search(expand=True),
            "static_weight0.65": make_search(static),
            "static_weight0.65_pt_en": make_search(static, expand=True),
            "static_weight0.35_pt_en": make_search(static, weight=0.35, expand=True),
            "static_weight0.15_pt_en": make_search(static, weight=0.15, expand=True),
        }
        results: dict[str, object] = {}
        for name, search in configs.items():
            entry = evaluate_retrieval(search, cases, k=3)
            returned = [len(search(q, 3)) for q in NEGATIVE]
            entry["negative"] = {"queries": len(NEGATIVE),
                                 "returned_per_query": returned,
                                 "false_positives_total": sum(returned)}
            results[name] = entry
            print(f"{name}: R@3={entry['recall_at_k']} MRR={entry['mrr']} "
                  f"hit@3={entry['hit_rate_at_k']} negative_fp={sum(returned)}/15")
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim EN paragraphs, {len(cases)} realistic PT "
            "queries (identical to run_realistic_pt.py), k=3, "
            "candidate_limit=500, baseline vs pt_en_expansion=True on lexical "
            "and the previously recorded static weight grid, 5 PT negatives"
        ),
        "corpus_records": len(records),
        "model_files": {
            name: {"sha256": _sha256(model_dir / name),
                   "bytes": (model_dir / name).stat().st_size}
            for name in ("model.safetensors", "tokenizer.json")
        },
        "negative_queries": NEGATIVE,
        "results": results,
        "limitations": [
            ("Dictionary author-written after seeing the 21 PT queries in the "
            "previous round; not a held-out estimate, unseen phrasing will "
            "score lower."),
            "One relevant record per query; author-written queries.",
            "Doc paragraphs are longer/cleaner than typical memory records.",
        ],
    }
    out = Path(__file__).with_name("results-realistic-pt-dict-2026-12-12.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"corpus={len(records)} cases={len(cases)} -> {out.name}")


if __name__ == "__main__":
    main()
