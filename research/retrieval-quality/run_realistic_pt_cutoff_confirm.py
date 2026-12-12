"""Confirm min_score=0.3 on FRESH PT queries (held-out for the cutoff).

The cutoff sweep (run_realistic_pt_cutoff.py) chose 0.3 on the 15 held-out
PT cases, spending that set for cutoff choice. This round freezes 15 NEW
realistic PT questions anchored to corpus paragraphs outside all 36 cases
used before (21 realistic + 15 held-out), plus 5 new PT negatives, written
before running anything; dictionary not re-read/edited.
Pre-registered decision rule: 0.3 is confirmed as documented opt-in
candidate if, vs min_score=0.0 on static 0.65 + PT->EN, it cuts negative
false positives by at least half while losing at most 1 hit (R@3).
No default changes in this round regardless of outcome.
Same protocol: 131-paragraph EN corpus, k=3, candidate_limit=500, pinned
static model (operator-supplied, no download in runtime).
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

from aurix import __version__
from aurix.evaluation.retrieval_quality import evaluate_retrieval
from aurix.memory.retrieval import retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder

CASES = [
    ("Autonomous changes should still be reviewed by a human",
     "mudança feita sozinho precisa de revisão humana antes de entrar?"),
    ("configure a local OpenAI-compatible server",
     "posso usar um servidor local compatível com OpenAI em vez do Ollama?"),
    ("code-continuation engine, not an instruction-following model",
     "o modelo n-gram segue instruções ou só continua código?"),
    ("default `trusted` mode runs on the host and is not a sandbox",
     "o modo trusted é um sandbox de verdade?"),
    ("authenticated sessions, or workflows requiring clicks",
     "site com login e cliques, ele navega sozinho?"),
    ("page references refer to source PDF pages",
     "a referência de página num PDF aponta pra página original?"),
    ("AURIX_MEMORY_BACKEND=postgres",
     "como uso Postgres ou Neon pra guardar a memória?"),
    ("Context retrieval is disabled by default",
     "a busca de contexto na memória já vem ligada por padrão?"),
    ("refuses additions/deletions, renames, binary patches",
     "aplicar proposta aceita arquivo novo, exclusão ou renomear?"),
    ("tamper-evident checksum, not a digital signature",
     "o digest do relatório é uma assinatura digital?"),
    ("optional numeric `confidence` from `0.0` to `1.0`",
     "registro de memória pode ter nível de confiança numérico?"),
    ("Training consent is separate from acceptance",
     "aceitar um registro já autoriza treinar com ele?"),
    ("does **not** autonomously crawl the Internet by default",
     "ele navega na internet sozinho pra estudar por padrão?"),
    ("not cryptographic proof or independent fact-checking",
     "revisão do operador prova que a descoberta é verdade?"),
    ("inspect the workspace operation lock without deleting",
     "como vejo o lock de operação sem apagar ele?"),
]

NEGATIVE = [
    "qual o preço do dólar hoje?",
    "como faço pão de queijo mineiro?",
    "quem ganhou a última Copa do Mundo?",
    "como troco o pneu do carro na estrada?",
    "qual a previsão do tempo pro fim de semana?",
]

THRESHOLDS = [0.0, 0.2, 0.3, 0.4]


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
    with tempfile.TemporaryDirectory(prefix="aurix-retrieval-pt-confirm-") as tmp:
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
    base = results["static_weight0.65_pt_en_min0.0"]
    cand = results["static_weight0.65_pt_en_min0.3"]
    hits_lost = round((base["recall_at_k"] - cand["recall_at_k"]) * len(cases))
    fp_base = base["negative"]["false_positives_total"]
    fp_cand = cand["negative"]["false_positives_total"]
    confirmed = fp_cand * 2 <= fp_base and hits_lost <= 1
    print(f"pre-registered rule: fp {fp_base}->{fp_cand}, hits_lost={hits_lost} "
          f"-> confirmed={confirmed}")
    payload = {
        "aurix_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "protocol": (
            f"{len(records)} verbatim EN paragraphs, 15 NEW PT cases anchored "
            "outside the 36 previously used + 5 new PT negatives, frozen "
            "before measuring, k=3, candidate_limit=500, PT->EN expansion "
            f"on, min_score {THRESHOLDS} for lexical and static 0.65; "
            "pre-registered rule: 0.3 confirmed if FP at least halved vs 0.0 "
            "and at most 1 hit lost; no default change"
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
        "decision": {"fp_min0.0": fp_base, "fp_min0.3": fp_cand,
                     "hits_lost_at_0.3": hits_lost, "confirmed": confirmed},
        "limitations": [
            "Author-written queries against known facts; one relevant each.",
            "15+5 cases only; small-sample noise is large.",
        ],
    }
    out = Path(__file__).with_name("results-realistic-pt-cutoff-confirm-2026-12-12.json")
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
