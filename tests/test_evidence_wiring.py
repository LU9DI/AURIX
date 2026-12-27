"""Evidence/provenance wiring on the real retrieval path.

KnowledgeIndex.search -> Orchestrator.knowledge_evidence -> run report.
Retrieved evidence is "pendente" (never verified fact), this path is
lexical BM25 only, and absent detection is a declared limitation.
No sealed batch is claimed or required.
"""

import hashlib
import json

from aurix.knowledge import KnowledgeIndex
from aurix.orchestrator import Orchestrator
from aurix.reports import verify_run_report, write_run_report
from aurix.retrieval_fusion import CONFIG

TEXT = "AURIX uses bounded context budgets and local retrieval."


def _indexed(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "architecture.md").write_text(TEXT, encoding="utf-8")
    index = KnowledgeIndex(tmp_path / ".aurix" / "knowledge.db")
    index.index_path(docs)
    return index


def test_search_hit_carries_provenance(tmp_path):
    hit = _indexed(tmp_path).search("bounded context budgets")[0]
    ev = hit["evidence"]
    assert ev["schema"] == "aurix.evidence/v1"
    assert ev["status"] == "pendente"
    assert ev["retriever"] == "bm25-lexical"
    assert ev["rank"] == hit["rank"] == 1
    assert ev["chunk"] == hit["chunk"]
    assert ev["score"] == hit["score"]
    assert ev["source_sha256"] == hashlib.sha256(TEXT.encode()).hexdigest()
    assert ev["chunk_sha256"] == hashlib.sha256(hit["content"].encode()).hexdigest()
    assert ev["absent_limitation"] == CONFIG.absent_limitation
    assert "95/95" in ev["absent_limitation"]


class _Provider:
    def generate(self, prompt, *, system=""):
        return json.dumps({"status": "final", "message": "ok"})


def test_orchestrator_and_report_preserve_provenance(tmp_path):
    _indexed(tmp_path)
    result = Orchestrator(_Provider(), workspace=tmp_path).run(
        "How do bounded context budgets help local retrieval?"
    )
    assert result.knowledge_evidence
    entry = result.knowledge_evidence[0]
    assert entry["source"] == "docs/architecture.md"
    ev = entry["evidence"]
    assert ev["source"] == "docs/architecture.md"  # relative, no abs path leak
    assert ev["status"] == "pendente"
    assert len(ev["source_sha256"]) == len(ev["chunk_sha256"]) == 64
    assert ev["absent_limitation"] == CONFIG.absent_limitation

    write_run_report(
        tmp_path, "report.json", task="t", result=result, provider="fake"
    )
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["knowledge_evidence"] == result.knowledge_evidence
    assert verify_run_report(tmp_path, "report.json")["valid"] is True
