"""Static embeddings (Model2Vec-style) on the real corpus, both regimes.

Origin: README.md in this directory — zero-shared-token paraphrases measured
hybrid hashing at 1/21 and recorded static embeddings as the next candidate,
to be measured behind the TextEmbedder protocol against 1/21 (blind),
21/21 (shared-token) and the negative-query false positives, never as a
presumed default.

Protocol: identical corpus/anchors as run_real.py + run_real_paraphrase.py
(129 verbatim paragraphs, 21 cases per regime, k=3, candidate_limit=500,
same 5 negatives). Configs: lexical, hybrid HashingEmbedder (same-run
control), hybrid StaticEmbedder at lexical_weight 0.65/0.35/0.15/0.05, and a
min_score sweep on the static 0.35 config. The model directory is supplied
by the operator (--model-dir or AURIX_STATIC_MODEL_DIR); this script never
downloads anything. Model file SHA-256 hashes and the operator-stated
provenance are recorded in the output so the measurement is tied to exact
weights. Runtime embed latency over the corpus is measured on this machine.

Honest limits: queries author-written against known facts, one relevant
record per query; the static table is derived from an external teacher
model, so provenance/licence/size are dependencies even at zero runtime
cost; a win here justifies an opt-in embedder, not a silent default.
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
from aurix.memory.hash_embedder import HashingEmbedder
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
    hashing = HashingEmbedder()

    records = corpus()
    anchors = [anchor for anchor, _ in CASES]
    if set(PARAPHRASES) != set(anchors):
        raise SystemExit("paraphrase anchors diverge from run_real.CASES")
    started = time.perf_counter()
    for _, content in records:
        static.embed(content)
    embed_ms = (time.perf_counter() - started) / len(records) * 1000

    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-static-") as tmp:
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

        def make_search(embedder=None, weight=0.65, min_score=0.0):
            def search(query: str, k: int) -> list[int]:
                return [
                    r["id"]
                    for r in retrieve_memories(
                        store, query, scope="bench", limit=k, candidate_limit=500,
                        embedder=embedder, lexical_weight=weight, min_score=min_score,
                    )
                ]

            return search

        configs = {
            "lexical": make_search(),
            "hashing_weight0.65": make_search(hashing),
            "static_weight0.65": make_search(static),
            "static_weight0.35": make_search(static, weight=0.35),
            "static_weight0.15": make_search(static, weight=0.15),
            "static_weight0.05": make_search(static, weight=0.05),
            "static_weight0.35_min0.30": make_search(static, weight=0.35, min_score=0.30),
            "static_weight0.35_min0.40": make_search(static, weight=0.35, min_score=0.40),
            "static_weight0.35_min0.50": make_search(static, weight=0.35, min_score=0.50),
        }
        results: dict[str, object] = {}
        for name, search in configs.items():
            entry: dict[str, object] = {}
            for regime, cases in regimes.items():
                entry[regime] = evaluate_retrieval(search, cases, k=3)
            returned = [len(search(query, 3)) for query in NEGATIVE]
            entry["negative"] = {
                "queries": len(NEGATIVE),
                "returned_per_query": returned,
                "false_positives_total": sum(returned),
            }
            results[name] = entry
            zero, shared_r = entry["zero_token"], entry["shared_token"]  # type: ignore[index]
            print(
                f"{name}: zero R@3={zero['recall_at_k']} MRR={zero['mrr']} | "
                f"shared R@3={shared_r['recall_at_k']} MRR={shared_r['mrr']} | "
                f"negative_fp={sum(returned)}/15"
            )

    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim paragraphs (same corpus as run_real.py), "
            "21 shared-token + 21 zero-shared-token cases (asserted), k=3, "
            "candidate_limit=500, lexical vs hashing control vs static embedder "
            "lexical_weight/min_score sweep, 5 negative queries"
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
            "mean_embed_ms_per_paragraph_this_machine": round(embed_ms, 3),
        },
        "corpus_records": len(records),
        "results": results,
        "limitations": [
            "Queries author-written against known facts; one relevant record per query.",
            "Static table derived from an external teacher; provenance/licence/size "
            "are dependencies even with zero runtime token/GPU cost.",
            "Zero shared tokens is stricter than typical user recall; this is the "
            "blind-regime bound, not production quality.",
            "Latency measured once on this machine over long paragraphs; not a "
            "cross-machine claim.",
        ],
    }
    out = Path(__file__).with_name("results-static-2026-12-11.json")
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"corpus={len(records)} embed_ms={embed_ms:.2f} -> {out.name}")


if __name__ == "__main__":
    main()
