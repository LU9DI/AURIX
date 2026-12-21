"""Corpus público técnico PT-BR: manifesto, split, pool e folha cega."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "benchmarks" / "qrels" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ct = _load("corpus_tecnico")
coleta = _load("coleta")

BODY = ("Este guia explica como configurar o serviço com segurança "
        "e como verificar se a instalação está funcionando para "
        "todos os usuários do sistema em produção. ") * 4


def _page(source, title, body=BODY):
    return (source, "https://example.invalid/pagina",
            "content/pt-br/pagina.md", f"# {title}\n\n{body}\n")


def test_fontes_pinadas_com_licenca_clara():
    assert {s["license"] for s in ct.SOURCES} <= {"CC-BY-4.0", "MIT"}
    assert all(len(s["commit"]) == 40 for s in ct.SOURCES)
    assert all(s["license_file"] for s in ct.SOURCES)


def test_manifesto_por_documento_com_consent_basis():
    docs, counters = ct.build_documents(
        [_page(ct.SOURCES[0], "Como configurar o serviço")])
    assert counters["kept"] == 1
    doc = docs[0]
    assert doc["license"] == "CC-BY-4.0"
    assert doc["consent_basis"]["basis"] == "licenca_publica"
    assert doc["consent_basis"]["licenca"] == "CC-BY-4.0"
    assert doc["url"] and doc["raw_path"] and len(doc["sha256"]) == 64


def test_exclui_segredo_email_curto_e_nao_pt():
    pages = [
        _page(ct.SOURCES[0], "Segredo no texto",
              BODY + " chave ghp_" + "a" * 30),
        _page(ct.SOURCES[0], "Contato da equipe",
              BODY + " escreva para alguem@exemplo.com hoje"),
        _page(ct.SOURCES[0], "Curto demais", "texto curto"),
        _page(ct.SOURCES[0], "English only section",
              ("This section explains how the system works and "
               "how users should configure every option. ") * 4),
    ]
    docs, counters = ct.build_documents(pages)
    assert docs == []
    assert counters["excluded_secret"] == 1
    assert counters["excluded_email"] == 1
    assert counters["excluded_tokens"] == 1
    assert counters["excluded_not_pt"] == 1


def test_dedupe_exato():
    page = _page(ct.SOURCES[1], "Como usar componentes")
    docs, counters = ct.build_documents([page, page])
    assert len(docs) == 1
    assert counters["excluded_duplicate"] == 1


def test_queries_split_e_pool_top10_folha_cega():
    pages = []
    for i in range(40):
        body = BODY + f" O tópico número {i} trata de configuração " \
                      f"avançada do módulo {i} para a equipe."
        pages.append(_page(ct.SOURCES[i % 3],
                           f"Como configurar o módulo {i}", body))
    docs, _ = ct.build_documents(pages)
    queries = ct.derive_queries(docs)
    assert len(queries) >= 30
    pool = ct.bm25_top10(docs, queries[:5])
    assert pool and all(
        sum(1 for r in pool if r["query_id"] == q["query_id"]) <= 10
        for q in queries[:5])
    folha = coleta.gerar_folha(pool)
    assert all(r["grau"] is None and r["anotador"] is None
               for r in folha)
    assert not any({"sistema", "rank", "score"} & set(r) for r in folha)


def test_good_views_marcados_sem_misturar_validacao():
    page = (ct.SOURCES[0], "https://example.invalid/x",
            "content/pt-br/docs/x.md",
            "# Como configurar o serviço\n\n" + BODY +
            "\n```bash\nkubectl apply -f x.yaml\n```\n")
    docs, _ = ct.build_documents([page])
    gv = docs[0]["good_views"]
    assert "doc+resumo" in gv["tipos"]
    assert "codigo+doc" in gv["tipos"]
    assert "pt+en-candidato" in gv["tipos"]
    assert gv["en_counterpart"]["raw_path"] == "content/en/docs/x.md"
    assert gv["en_counterpart"]["status"].endswith("nao_baixado")
    assert "shadow" in gv["uso"]
