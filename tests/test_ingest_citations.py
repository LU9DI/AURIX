"""Multi-format ingestion + auditable citations on the real path.

Index (docx/xlsx/pptx/odt/epub/eml/csv/json/html/md) -> search with
locator/citation_id -> Orchestrator answer audited against retrieved
evidence -> run report. Retrieved evidence stays "pendente": a valid
citation proves provenance, never truth. No sealed batch is touched.
"""

import hashlib
import importlib.util
import json
import re
import sqlite3
import sys
import types
import zipfile

import pytest

from aurix.ingest import IngestError, extract_document
from aurix.knowledge import KnowledgeIndex, audit_citations
from aurix.orchestrator import Orchestrator
from aurix.reports import verify_run_report, write_run_report

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def _zip(path, members):
    with zipfile.ZipFile(path, "w") as archive:
        for name, body in members.items():
            archive.writestr(name, body)


def _corpus(root):
    root.mkdir()
    (root / "guia.md").write_text(
        "# Guia\n\n## Instalacao\nneedle-md instala localmente.\n", encoding="utf-8"
    )
    (root / "dados.csv").write_text("nome,valor\nneedle-csv,42\n", encoding="utf-8")
    (root / "config.json").write_text(
        json.dumps({"servico": {"nome": "needle-json"}}), encoding="utf-8"
    )
    (root / "pagina.html").write_text(
        "<html><head><title>T</title><script>needle-script</script></head>"
        "<body><h1>Secao</h1><p>needle-html visivel</p></body></html>",
        encoding="utf-8",
    )
    (root / "mail.eml").write_bytes(
        b"Subject: needle-eml assunto\nFrom: a@example.invalid\n"
        b"Content-Type: text/plain; charset=utf-8\n\ncorpo needle-eml\n"
    )
    _zip(root / "doc.docx", {"word/document.xml":
        f'<w:document {W}><w:body>'
        "<w:p><w:r><w:t>primeiro paragrafo</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>needle-docx segundo</w:t></w:r></w:p>"
        "</w:body></w:document>"})
    _zip(root / "plan.xlsx", {
        "xl/sharedStrings.xml": f'<sst {S}><si><t>needle-xlsx</t></si></sst>',
        "xl/workbook.xml": f'<workbook {S} {R}><sheets>'
        '<sheet name="Vendas" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels":
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<worksheet {S}><sheetData>'
        '<row r="7"><c r="A7" t="s"><v>0</v></c><c r="B7"><v>42</v></c></row>'
        "</sheetData></worksheet>",
    })
    _zip(root / "slides.pptx", {"ppt/slides/slide2.xml":
        '<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><p:cSld><a:p><a:r>'
        "<a:t>needle-pptx</a:t></a:r></a:p></p:cSld></p:sld>"})
    _zip(root / "nota.odt", {"content.xml":
        '<office:document-content xmlns:office="urn:o" xmlns:text="urn:t">'
        "<office:body><office:text><text:p>needle-odt</text:p>"
        "</office:text></office:body></office:document-content>"})
    _zip(root / "livro.epub", {"OEBPS/cap1.xhtml":
        "<html><body><h1>Capitulo</h1><p>needle-epub</p></body></html>"})
    return root


def test_multi_format_index_search_locator_and_resolve(tmp_path):
    docs = _corpus(tmp_path / "docs")
    index = KnowledgeIndex(tmp_path / ".aurix" / "knowledge.db")
    result = index.index_path(docs)
    assert result["indexed_files"] == 10, result
    assert result["skipped_files"] == 0, result
    assert set(result["formats"]) == {
        "md", "csv", "json", "html", "eml", "docx", "xlsx", "pptx", "odt", "epub"
    }
    expected = {
        "needle-md": ("md", "section"), "needle-csv": ("csv", "rows"),
        "needle-json": ("json", "json"), "needle-html": ("html", "html"),
        "needle-eml": ("eml", None), "needle-docx": ("docx", "paragraph"),
        "needle-xlsx": ("xlsx", "sheet_rows"), "needle-pptx": ("pptx", "slide"),
        "needle-odt": ("odt", "paragraph"), "needle-epub": ("epub", "html"),
    }
    for needle, (fmt, kind) in expected.items():
        hit = index.search(needle)[0]
        assert hit["format"] == fmt, hit
        if kind:
            assert hit["locator"]["kind"] == kind, hit
        ev = hit["evidence"]
        assert ev["status"] == "pendente"
        assert ev["citation_id"] == hit["citation_id"]
        assert ev["locator"] == hit["locator"]
        raw = open(hit["source"], "rb").read()
        assert ev["source_sha256"] == hashlib.sha256(raw).hexdigest()
        resolved = index.resolve_citation(hit["citation_id"])
        assert resolved["source_file_status"] == "match"
        assert needle in resolved["content"]
    assert index.search("needle-xlsx")[0]["locator"]["sheet"] == "Vendas"
    assert index.search("needle-xlsx")[0]["locator"]["row_start"] == 7
    assert index.search("needle-pptx")[0]["locator"]["slide"] == 2
    assert index.search("needle-docx")[0]["locator"]["paragraph"] == 2
    assert not index.search("needle-script")  # script content never indexed
    assert index.resolve_citation("aurix:cite:000000000000:1:000000000000") is None
    assert index.resolve_citation("inventada") is None

    # Changed source file is detectable by the auditor.
    hit = index.search("needle-md")[0]
    (docs / "guia.md").write_text("# Guia\n\nmudou\n", encoding="utf-8")
    assert index.resolve_citation(hit["citation_id"])["source_file_status"] == "changed"


def test_pdf_page_locator_and_missing_dependency_reason(tmp_path, monkeypatch):
    if importlib.util.find_spec("pypdf") is None:
        docs = tmp_path / "docs"
        docs.mkdir()
        (docs / "a.pdf").write_bytes(b"%PDF-1.4 fake")
        result = KnowledgeIndex(tmp_path / "db").index_path(docs)
        assert result["skipped_reasons"] == {"pdf_dependency_missing": 1}
    fake = types.ModuleType("pypdf")

    class _Page:
        def extract_text(self):
            return "needle-pdf pagina"

    class _Reader:
        is_encrypted = False
        pages = [_Page(), _Page()]

        def __init__(self, *a, **k):
            pass

    fake.PdfReader = _Reader
    monkeypatch.setitem(sys.modules, "pypdf", fake)
    doc = extract_document("a.pdf", b"%PDF-fake")
    assert [s.locator["page"] for s in doc.segments] == [1, 2]


def test_corrupt_and_hostile_files_skipped_with_reason_and_pruned(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "ok.md").write_text("needle-ok texto", encoding="utf-8")
    index = KnowledgeIndex(tmp_path / "db")
    assert index.index_path(docs)["indexed_files"] == 1
    (docs / "ok.md").write_bytes(b"\x00\x01binary needle-ok")
    _zip(docs / "bad.docx", {"word/document.xml": "<w:document><unclosed>"})
    (docs / "ent.xml").write_text(
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "needle-ent">]><x>&e;</x>',
        encoding="utf-8",
    )
    result = index.index_path(docs)
    assert result["skipped_reasons"]["binary_content"] == 1
    assert result["skipped_reasons"]["xml_entities_refused"] == 1
    assert result["removed_files"] >= 1
    assert not index.search("needle-ok")  # stale chunks pruned, not trusted
    with pytest.raises(IngestError):
        extract_document("x.bin", b"data")


def test_legacy_index_migrates_and_reindexes(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "a.md"
    doc.write_text("needle-legacy texto", encoding="utf-8")
    db = tmp_path / "knowledge.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE chunks (id INTEGER PRIMARY KEY, source TEXT NOT NULL, "
            "fingerprint TEXT NOT NULL, chunk_no INTEGER NOT NULL, content TEXT NOT NULL, "
            "terms TEXT NOT NULL, UNIQUE(source, fingerprint, chunk_no))"
        )
        conn.execute(
            "CREATE TABLE indexed_sources (root TEXT NOT NULL, source TEXT NOT NULL, "
            "fingerprint TEXT NOT NULL, PRIMARY KEY(root, source))"
        )
        conn.execute(
            "INSERT INTO chunks(source, fingerprint, chunk_no, content, terms) "
            "VALUES (?, 'legacy', 0, 'needle-legacy texto', 'needle-legacy texto')",
            (str(doc),),
        )
    index = KnowledgeIndex(db)  # additive migration, no crash on legacy rows
    assert index.search("needle-legacy")[0]["locator"] == {"kind": "chunk"}
    result = index.index_path(docs)  # extractor_version mismatch re-extracts
    assert result["indexed_files"] == 1
    hit = index.search("needle-legacy")[0]
    assert hit["format"] == "md" and hit["locator"]["kind"] == "section"


class _CitingProvider:
    def __init__(self, cite=True):
        self.cite = cite
        self.prompt = ""

    def generate(self, prompt, *, system=""):
        self.prompt = prompt
        found = re.search(r"aurix:cite:[0-9a-f]{12}:\d+:[0-9a-f]{12}", prompt)
        if self.cite and found:
            message = (
                f"Instala localmente [{found.group(0)}]. "
                "Inventado [aurix:cite:ffffffffffff:9:ffffffffffff]."
            )
        else:
            message = "Instala localmente."
        return json.dumps({"status": "final", "message": message})


def _orchestrator(tmp_path, provider):
    docs = tmp_path / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "guia.md").write_text(
        "# Guia\n\nneedle-md instala localmente sem nuvem.\n", encoding="utf-8"
    )
    KnowledgeIndex(tmp_path / ".aurix" / "knowledge.db").index_path(docs)
    return Orchestrator(provider, workspace=tmp_path).run(
        "Como needle-md instala localmente?"
    )


def test_answer_citations_audited_invalid_stripped_and_reported(tmp_path):
    provider = _CitingProvider(cite=True)
    result = _orchestrator(tmp_path, provider)
    assert "citation_id" in provider.prompt
    audit = result.citation_audit
    assert audit["status"] == "cited_with_invalid"
    assert len(audit["valid"]) == 1 and len(audit["invalid"]) == 1
    assert audit["valid"][0] in result.message
    assert "ffffffffffff" not in result.message  # invented citation stripped
    assert "Fontes citadas" in result.message
    assert "docs/guia.md" in result.message
    assert result.knowledge_evidence[0]["citation_id"] == audit["valid"][0]
    assert result.trace[0]["citations_invalid"] == 1

    write_run_report(tmp_path, "report.json", task="t", result=result, provider="fake")
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["citation_audit"] == audit
    assert report["knowledge_evidence"] == result.knowledge_evidence
    assert verify_run_report(tmp_path, "report.json")["valid"] is True


def test_uncited_answer_lists_retrieved_sources_as_pending(tmp_path):
    result = _orchestrator(tmp_path, _CitingProvider(cite=False))
    assert result.citation_audit["status"] == "retrieved_but_uncited"
    assert "não citadas pelo modelo" in result.message
    assert result.citation_audit["retrieved"][0] in result.message
    assert audit_citations("sem fonte", [])["status"] == "no_retrieved_evidence"
