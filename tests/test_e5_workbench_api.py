"""e5 real no workbench (fail-closed sem modelo local) + UI/API mínima."""
import http.client
import json
import threading

import pytest

from aurix.e5_local import (
    E5SemanticRanker,
    E5Unavailable,
    build_retriever,
    probe_e5,
)
from aurix.knowledge import KnowledgeIndex
from aurix.workbench_api import make_server


def _index(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "pt.md").write_text(
        "# Instalação\n\ncomo instala o needle localmente com seguranca.\n",
        encoding="utf-8")
    (docs / "en.md").write_text(
        "# Deployment\n\nthe needle deployment guide for local setup.\n",
        encoding="utf-8")
    index = KnowledgeIndex(tmp_path / "k.db")
    index.index_path(docs)
    return index


class _FakeEmbedder:
    """Deterministic stand-in for the ONNX embedder (tests only)."""

    status = {"available": True, "model": "fake-e5-fixture"}

    def embed_query(self, query):
        return [1.0, 0.0]

    def embed_passages(self, texts):
        # English deployment chunk is semantically closest to the query.
        return [[1.0, 0.0] if "deployment" in t else [0.0, 1.0]
                for t in texts]


def test_probe_absent_model_is_honest_and_never_downloads(tmp_path,
                                                          monkeypatch):
    monkeypatch.delenv("AURIX_E5_MODEL_DIR", raising=False)
    status = probe_e5(tmp_path / "sem-modelo")
    assert status["available"] is False
    assert status["download"] == "never"
    assert any("não encontrado localmente" in r for r in status["reasons"])


def test_strict_e5_fails_closed_without_local_model(tmp_path):
    index = _index(tmp_path)
    with pytest.raises(E5Unavailable):
        build_retriever(index, model_dir=tmp_path / "sem-modelo",
                        strict_e5=True)


def test_without_model_search_is_labelled_bm25_only(tmp_path):
    index = _index(tmp_path)
    retriever = build_retriever(index, corpus_lang="pt",
                                model_dir=tmp_path / "sem-modelo")
    result = retriever.search("como instala o needle")
    assert result["mode"] == "bm25-only"
    assert result["semantic"]["available"] is False
    assert result["semantic"]["reasons"]
    assert result["hits"]


def test_ranker_surfaces_cross_lang_hit_bm25_missed(tmp_path):
    index = _index(tmp_path)
    ranker = E5SemanticRanker(index, _FakeEmbedder())
    from aurix.workbench import HybridRetriever

    retriever = HybridRetriever(index, semantic=ranker, corpus_lang="en",
                                semantic_status=ranker.status)
    result = retriever.search("como instala o needle", limit=2)
    assert result["mode"] == "hybrid-rrf" and result["w_e5"] == 1.0
    sources = [h["source"] for h in result["hits"]]
    assert any(s.endswith("en.md") for s in sources)
    assert result["semantic"]["ranker"] == "e5-cosine"
    assert result["semantic"]["chunks_scanned"] == 2
    assert result["semantic"]["scan_truncated"] is False
    # Second search reuses cached passage embeddings.
    retriever.search("como instala o needle", limit=2)
    assert ranker.status()["cached_passages"] == 2


def test_ranker_scan_bound_is_reported(tmp_path):
    index = _index(tmp_path)
    ranker = E5SemanticRanker(index, _FakeEmbedder(), max_chunks=1)
    assert len(ranker("needle", [], 5)) == 1
    assert ranker.status()["scan_truncated"] is True
    assert len(index.all_chunks(limit=1)) == 1


@pytest.fixture()
def api(tmp_path):
    index = _index(tmp_path)
    retriever = build_retriever(index, corpus_lang="pt",
                                model_dir=tmp_path / "sem-modelo")
    server = make_server(index, retriever, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def _request(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(method, path,
                 body=json.dumps(body) if body is not None else None,
                 headers={"Content-Type": "application/json"})
    response = conn.getresponse()
    data = response.read().decode("utf-8")
    conn.close()
    return response.status, data


def test_api_health_search_ui_and_errors(api):
    status, body = _request(api, "GET", "/api/health")
    health = json.loads(body)
    assert status == 200 and health["index"]["chunks"] == 2
    assert health["semantic"]["available"] is False  # honesto, sem e5

    status, body = _request(api, "GET", "/api/search?q=instala+needle")
    result = json.loads(body)
    assert status == 200 and result["mode"] == "bm25-only"
    assert result["hits"][0]["citation_id"].startswith("aurix:cite:")

    status, body = _request(api, "POST", "/api/search",
                            {"query": "instala needle", "limit": 1})
    assert status == 200 and len(json.loads(body)["hits"]) == 1

    status, body = _request(api, "GET", "/")
    assert status == 200 and "Aurix Workbench" in body

    assert _request(api, "GET", "/api/search?q=")[0] == 400
    assert _request(api, "GET", "/nada")[0] == 404
    assert _request(api, "POST", "/api/search", {"query": ""})[0] == 400
