"""Chunked (max-pooled window) static embeddings on the real corpus.

Origin: README.md in this directory — after the static embedder reached
9/21 zero-shared-token (run_static.py), the recorded next steps were more
realistic recall queries and chunking long records before any default.
This runs the chunking half: a static embedder averages token vectors, so
a relevant sentence inside a long paragraph is diluted by unrelated
tokens; scoring the best overlapping window (``embed_chunk_chars`` in
``aurix/memory/retrieval.py``) should remove that dilution. Max-pooling
also gives unrelated long records more chances to match, so the negative
queries are the control that can kill the idea.

Protocol: identical corpus/anchors as run_static.py (129 verbatim
paragraphs, 21 shared-token + 21 zero-shared-token cases, k=3,
candidate_limit=500, same 5 negatives), same operator-supplied model
directory (never downloaded here), whole-record controls at
lexical_weight 0.05/0.35 in the same run, chunk windows 200/400/800
chars at weight 0.05 and 400 at 0.35. Model SHA-256 recorded.

Honest limits: n=21 per regime, author-written queries, one relevant
record per query; a win justifies keeping the opt-in, not a new default.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from run_real import CASES, NEGATIVE, corpus
from run_real_paraphrase import PARAPHRASES

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.retrieval import _tokens, retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model-dir",
        default=os.environ.get("AURIX_STATIC_MODEL_DIR"),
        help="local static model directory (model.safetensors + tokenizer.json)",
    )
    parser.add_argument(
        "--provenance",
        default="unspecified",
        help="operator-stated model origin, e.g. 'minishlab/potion-base-8M@<rev> (MIT)'",
    )
    args = parser.parse_args()
    if not args.model_dir:
        raise SystemExit("pass --model-dir or set AURIX_STATIC_MODEL_DIR (no download is done)")
    model_dir = Path(args.model_dir)
    static = StaticEmbedder(model_dir)
    records = corpus()

    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-chunking-") as tmp:
        store = SQLiteMemory(Path(tmp) / "memory.db")
        ids = [store.add("bench", content) for _, content in records]
        regimes: dict[str, list[dict[str, object]]] = {"shared_token": [], "zero_token": []}
        for anchor, shared_query in CASES:
            hits = [i for i, (_, c) in enumerate(records) if anchor in c]
            if len(hits) != 1:
                raise SystemExit(f"anchor {anchor!r}: {len(hits)} corpus hits, want 1")
            paraphrase = PARAPHRASES[anchor]
            shared = set(_tokens(paraphrase)) & set(_tokens(records[hits[0]][1]))
            if shared:
                raise SystemExit(f"anchor {anchor!r}: shared tokens {sorted(shared)}")
            regimes["shared_token"].append(
                {"query": shared_query, "relevant": [ids[hits[0]]], "anchor": anchor}
            )
            regimes["zero_token"].append(
                {"query": paraphrase, "relevant": [ids[hits[0]]], "anchor": anchor}
            )

        def make_search(weight=0.05, chunk_chars=None):
            def search(query: str, k: int) -> list[int]:
                return [
                    r["id"]
                    for r in retrieve_memories(
                        store,
                        query,
                        scope="bench",
                        limit=k,
                        candidate_limit=500,
                        embedder=static,
                        lexical_weight=weight,
                        embed_chunk_chars=chunk_chars,
                    )
                ]

            return search

        configs = {
            "whole_weight0.05": make_search(),
            "whole_weight0.35": make_search(weight=0.35),
            "chunk200_weight0.05": make_search(chunk_chars=200),
            "chunk400_weight0.05": make_search(chunk_chars=400),
            "chunk800_weight0.05": make_search(chunk_chars=800),
            "chunk400_weight0.35": make_search(weight=0.35, chunk_chars=400),
        }
        results: dict[str, object] = {}
        for name, search in configs.items():
            started = time.perf_counter()
            entry: dict[str, object] = {}
            for regime, cases in regimes.items():
                entry[regime] = evaluate_retrieval(search, cases, k=3)
            returned = [len(search(query, 3)) for query in NEGATIVE]
            entry["negative"] = {
                "queries": len(NEGATIVE),
                "returned_per_query": returned,
                "false_positives_total": sum(returned),
            }
            entry["wall_seconds_47_queries_this_machine"] = round(time.perf_counter() - started, 3)
            results[name] = entry
            zero, shared_r = entry["zero_token"], entry["shared_token"]  # type: ignore[index]
            print(
                f"{name}: zero R@3={zero['recall_at_k']} MRR={zero['mrr']} | "
                f"shared R@3={shared_r['recall_at_k']} MRR={shared_r['mrr']} | "
                f"negative_fp={sum(returned)}/15 | {entry['wall_seconds_47_queries_this_machine']}s"
            )

    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim paragraphs (same corpus as run_real.py), "
            "21 shared-token + 21 zero-shared-token cases (asserted), k=3, "
            "candidate_limit=500, static embedder whole-record control vs "
            "max-pooled overlapping chunk windows 200/400/800 chars, "
            "5 negative queries"
        ),
        "model": {
            "provenance_operator_stated": args.provenance,
            "dimensions": static.dimensions,
            "files_sha256": {
                name: _sha256(model_dir / name)
                for name in ("model.safetensors", "tokenizer.json")
            },
            "sizes_bytes": {
                name: (model_dir / name).stat().st_size
                for name in ("model.safetensors", "tokenizer.json")
            },
        },
        "corpus_records": len(records),
        "corpus_char_lengths": {
            "min": min(len(c) for _, c in records),
            "median": sorted(len(c) for _, c in records)[len(records) // 2],
            "max": max(len(c) for _, c in records),
        },
        "results": results,
        "limitations": [
            (
                "n=21 per regime; queries author-written against known facts; "
                "one relevant record per query."
            ),
            (
                "Max-pooling raises unrelated long-record scores too; negative "
                "false positives are reported, not hidden."
            ),
            (
                "Static table derived from an external teacher; provenance/"
                "licence/size are dependencies even at zero runtime cost."
            ),
            (
                "Wall time measured once on this machine with embedder cache; "
                "not a cross-machine claim."
            ),
        ],
    }
    out = Path(__file__).with_name("results-chunking-2026-12-11.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"corpus={len(records)} -> {out.name}")


if __name__ == "__main__":
    main()
