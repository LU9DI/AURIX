"""Evaluate the Aurix product path on real Belebele PT->EN.

Indexes unique English passages through KnowledgeIndex, searches the
Portuguese questions through HybridRetriever with real local e5
(fail-closed), and reports hit@1/3/10, MRR and citation resolution.
No download: corpus JSONL and e5 model must already be on disk.
Dev protocol only -- no sealed lot, no absent claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import time
from pathlib import Path

from aurix.e5_local import build_retriever
from aurix.knowledge import KnowledgeIndex, audit_citations


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate(corpus_dir: Path, model_dir: Path,
             limit_questions: int | None = None) -> dict:
    en = load_jsonl(corpus_dir / "eng_Latn.jsonl")
    pt = load_jsonl(corpus_dir / "por_Latn.jsonl")
    if limit_questions:
        pt = pt[:limit_questions]
    passages: dict[str, str] = {}
    for row in en:
        passages.setdefault(row["link"], row["flores_passage"])
    started = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        corpus = root / "corpus"
        corpus.mkdir()
        link_by_source: dict[str, str] = {}
        for i, (link, text) in enumerate(sorted(passages.items())):
            doc = corpus / f"doc{i:04d}.txt"
            doc.write_text(text, encoding="utf-8")
            link_by_source[str(doc.resolve())] = link
        index = KnowledgeIndex(root / "knowledge.db")
        indexed = index.index_path(corpus)
        retriever = build_retriever(index, corpus_lang="en",
                                    model_dir=model_dir, strict_e5=True)
        hits = {1: 0, 3: 0, 10: 0}
        mrr = 0.0
        modes: dict[str, int] = {}
        cited: set[str] = set()
        audit_statuses: dict[str, int] = {}
        for row in pt:
            result = retriever.search(row["question"], limit=10)
            modes[result["mode"]] = modes.get(result["mode"], 0) + 1
            links = [link_by_source.get(h["source"])
                     for h in result["hits"]]
            for k in hits:
                if row["link"] in links[:k]:
                    hits[k] += 1
            if row["link"] in links:
                mrr += 1.0 / (links.index(row["link"]) + 1)
            cited.update(h["citation_id"] for h in result["hits"])
            if result["hits"]:
                audit = audit_citations(
                    f"Resposta [{result['hits'][0]['citation_id']}]",
                    result["hits"])
                audit_statuses[audit["status"]] = \
                    audit_statuses.get(audit["status"], 0) + 1
        resolved = 0
        for citation_id in cited:
            hit = index.resolve_citation(citation_id)
            if hit and hit["citation_id"] == citation_id and \
                    hit.get("source_file_status") == "match":
                resolved += 1
        return {
            "schema": "aurix.belebele-product-eval/v1",
            "protocol": "Belebele PT question -> EN passages, product "
                        "KnowledgeIndex+HybridRetriever+local e5, dev",
            "passages": len(passages),
            "questions": len(pt),
            "indexed": indexed,
            "hit_at_1": hits[1], "hit_at_3": hits[3],
            "hit_at_10": hits[10],
            "mrr_at_10": round(mrr / max(1, len(pt)), 6),
            "modes": modes,
            "citations_unique": len(cited),
            "citations_resolved_match": resolved,
            "citation_audit_statuses": audit_statuses,
            "semantic": retriever.semantic_status(),
            "corpus_sha256": {
                name: hashlib.sha256(
                    (corpus_dir / name).read_bytes()).hexdigest()
                for name in ("eng_Latn.jsonl", "por_Latn.jsonl")},
            "seconds": round(time.time() - started, 1),
            "absent_limitation": "declared; not measured here",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", required=True, type=Path)
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--limit-questions", type=int, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    result = evaluate(args.corpus_dir, args.model_dir,
                      args.limit_questions)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
