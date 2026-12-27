"""Multi-format, local-only document ingestion for the knowledge index.

Stdlib extractors (PDF via the optional ``pypdf`` extra) turn each file into
bounded text segments that keep an auditable locator (page, sheet/row,
slide, section, line range, JSON path, ...). Extraction never executes
content, never follows external references, and fails closed with a named
reason instead of silently indexing garbage. A segment is evidence with
status "pendente" downstream -- extraction proves provenance, not truth.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

EXTRACTOR_VERSION = "aurix-ingest/v1"
MAX_EXTRACTED_CHARS = 12_000_000
MAX_SEGMENTS = 50_000
MAX_ZIP_MEMBERS = 2_000
MAX_ZIP_UNCOMPRESSED = 64 * 1024 * 1024
MAX_MEMBER_BYTES = 32 * 1024 * 1024
_GROUP_CHARS = 1400

TEXT_SUFFIXES = {
    ".txt", ".md", ".markdown", ".rst", ".log",
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".hpp",
    ".cs", ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".scala", ".sh",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".css", ".sql",
}
STRUCTURED_SUFFIXES = {".csv", ".tsv", ".json", ".jsonl", ".ndjson", ".xml", ".html", ".htm"}
OFFICE_SUFFIXES = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".epub"}
SUPPORTED_SUFFIXES = TEXT_SUFFIXES | STRUCTURED_SUFFIXES | OFFICE_SUFFIXES | {".pdf", ".eml"}


class IngestError(ValueError):
    """Extraction refused; ``reason`` is a stable, content-free code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class Segment:
    text: str
    locator: dict[str, Any]


@dataclass
class IngestedDocument:
    format: str
    segments: list[Segment] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _clean(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text.replace("\r\n", "\n")).strip()


def _finish(fmt: str, segments: list[Segment], warnings: list[str] | None = None):
    segments = [s for s in segments if s.text.strip()]
    if len(segments) > MAX_SEGMENTS:
        raise IngestError("too_many_segments")
    if sum(len(s.text) for s in segments) > MAX_EXTRACTED_CHARS:
        raise IngestError("extracted_too_large")
    if not segments:
        raise IngestError("no_extractable_text")
    return IngestedDocument(fmt, segments, warnings or [])


def _decode(raw: bytes) -> tuple[str, str]:
    if b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe", b"\xfe\xff",
                                                       b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        raise IngestError("binary_content")
    for bom, enc in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe\x00\x00", "utf-32"),
                     (b"\x00\x00\xfe\xff", "utf-32"), (b"\xff\xfe", "utf-16"),
                     (b"\xfe\xff", "utf-16")):
        if raw.startswith(bom):
            return raw.decode(enc, errors="replace"), enc
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "cp1252"


def _group(lines: list[tuple[str, dict[str, Any]]], kind: str,
           start_key: str, end_key: str, extra: dict[str, Any] | None = None):
    """Group (line, locator) pairs into bounded segments keeping the range."""
    segments, buf, first, last = [], [], None, None

    def flush():
        if buf:
            loc = {"kind": kind, **(extra or {}), **carry, start_key: first, end_key: last}
            segments.append(Segment("\n".join(buf), loc))

    carry: dict[str, Any] = {}

    for line, loc in lines:
        value = loc[start_key]
        if buf and sum(len(x) + 1 for x in buf) + len(line) > _GROUP_CHARS:
            flush()
            buf, first = [], None
        if first is None:
            first = value
            carry = {k: loc[k] for k in ("section", "tag") if k in loc}
        buf.append(line)
        last = loc.get(end_key, value)
    flush()
    return segments


def _text_segments(text: str, suffix: str) -> list[Segment]:
    lines = text.split("\n")
    if suffix in {".md", ".markdown"}:
        segments, heading, buf, start = [], None, [], 1

        def flush(end: int):
            body = "\n".join(buf).strip()
            if body:
                loc: dict[str, Any] = {"kind": "section", "line_start": start, "line_end": end}
                if heading:
                    loc["section"] = heading[:200]
                segments.append(Segment(body, loc))

        for i, line in enumerate(lines, 1):
            match = re.match(r"#{1,6}\s+(.+)", line)
            if match:
                flush(i - 1)
                heading, buf, start = match.group(1).strip(), [line], i
            else:
                if not buf:
                    start = i
                buf.append(line)
        flush(len(lines))
        # Long sections are sub-chunked by the index, locator preserved.
        return segments
    pairs, para, para_start = [], [], 1
    for i, line in enumerate(lines, 1):
        if line.strip():
            if not para:
                para_start = i
            para.append(line.rstrip())
        elif para:
            pairs.append(("\n".join(para), {"line_start": para_start, "line_end": i - 1}))
            para = []
    if para:
        pairs.append(("\n".join(para), {"line_start": para_start, "line_end": len(lines)}))
    return _group(pairs, "lines", "line_start", "line_end")


def _csv_segments(text: str, suffix: str) -> list[Segment]:
    sample = text[:8192]
    delimiter = "\t" if suffix == ".tsv" else ","
    if suffix == ".csv":
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            pass
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        raise IngestError("no_extractable_text")
    header = [c.strip() or f"col{i + 1}" for i, c in enumerate(rows[0])]
    pairs = []
    for n, row in enumerate(rows[1:], 2):
        cells = [f"{header[i] if i < len(header) else f'col{i + 1}'}: {c.strip()}"
                 for i, c in enumerate(row) if c.strip()]
        if cells:
            pairs.append((" | ".join(cells), {"row_start": n, "row_end": n}))
    if not pairs:  # header-only file is still searchable evidence
        pairs = [(" | ".join(header), {"row_start": 1, "row_end": 1})]
    return _group(pairs, "rows", "row_start", "row_end", {"columns": header[:32]})


def _json_leaves(value: Any, path: str, out: list[tuple[str, dict[str, Any]]]) -> None:
    if isinstance(value, dict):
        for key in sorted(value, key=str):
            _json_leaves(value[key], f"{path}.{key}", out)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            _json_leaves(item, f"{path}[{i}]", out)
    elif value is not None:
        out.append((f"{path}: {value}", {"path_start": path, "path_end": path}))
    if len(out) > MAX_SEGMENTS:
        raise IngestError("too_many_segments")


def _json_segments(text: str, suffix: str, warnings: list[str]) -> list[Segment]:
    if suffix in {".jsonl", ".ndjson"}:
        pairs = []
        for n, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                leaves: list = []
                _json_leaves(json.loads(line), "$", leaves)
                body = "; ".join(t for t, _ in leaves) or line.strip()
            except (json.JSONDecodeError, IngestError):
                body = line.strip()
                warnings.append("jsonl_line_unparsed")
            pairs.append((body, {"line_start": n, "line_end": n}))
        return _group(pairs, "lines", "line_start", "line_end")
    try:
        leaves = []
        _json_leaves(json.loads(text), "$", leaves)
    except json.JSONDecodeError:
        warnings.append("json_unparsed_fallback_text")
        return _text_segments(text, ".txt")
    if not leaves:
        raise IngestError("no_extractable_text")
    return _group(leaves, "json", "path_start", "path_end")


class _HTMLBlocks(HTMLParser):
    BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "title", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str]] = []
        self._tag: str | None = None
        self._buf: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self._skip += 1
        elif tag in self.BLOCKS and not self._skip:
            self._flush()
            self._tag, self._buf = tag, []
        elif tag in {"td", "th"} and self._tag == "tr":
            self._buf.append(" | ")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1
        elif tag == self._tag:
            self._flush()

    def handle_data(self, data):
        if self._tag and not self._skip:
            self._buf.append(data)

    def _flush(self):
        if self._tag:
            text = _clean(" ".join(self._buf))
            if text:
                self.blocks.append((self._tag, text))
        self._tag, self._buf = None, []


def _html_segments(text: str, extra: dict[str, Any] | None = None) -> list[Segment]:
    parser = _HTMLBlocks()
    parser.feed(text)
    parser._flush()
    pairs, heading = [], None
    for n, (tag, block) in enumerate(parser.blocks, 1):
        if tag.startswith("h") or tag == "title":
            heading = block[:200]
        loc: dict[str, Any] = {"block_start": n, "block_end": n}
        pairs.append((block, loc))
        if heading:
            pairs[-1][1]["section"] = heading
    if not pairs:
        raise IngestError("no_extractable_text")
    return _group(pairs, "html", "block_start", "block_end", extra)


def _xml_root(raw: bytes):
    if b"<!ENTITY" in raw[:65536].upper():
        raise IngestError("xml_entities_refused")
    try:
        return ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise IngestError("xml_unparsed") from exc


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_segments(raw: bytes) -> list[Segment]:
    root = _xml_root(raw)
    pairs = []
    for n, elem in enumerate(root.iter(), 1):
        if elem.text and elem.text.strip() and len(list(elem)) == 0:
            pairs.append((f"{_local(elem.tag)}: {_clean(elem.text)}",
                          {"element_start": n, "element_end": n, "tag": _local(elem.tag)}))
    if not pairs:
        raise IngestError("no_extractable_text")
    return _group(pairs, "xml", "element_start", "element_end")


def _open_zip(raw: bytes) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise IngestError("archive_unparsed") from exc
    infos = archive.infolist()
    if len(infos) > MAX_ZIP_MEMBERS:
        raise IngestError("archive_too_many_members")
    total = sum(i.file_size for i in infos)
    if total > MAX_ZIP_UNCOMPRESSED:
        raise IngestError("archive_too_large_uncompressed")
    compressed = sum(i.compress_size for i in infos) or 1
    if total > 10 * 1024 * 1024 and total / compressed > 200:
        raise IngestError("archive_suspicious_ratio")
    return archive


def _member(archive: zipfile.ZipFile, name: str) -> bytes:
    info = archive.getinfo(name)
    if info.file_size > MAX_MEMBER_BYTES:
        raise IngestError("archive_member_too_large")
    return archive.read(name)


def _texts(elem, names: set[str]) -> str:
    return _clean(" ".join(t for e in elem.iter() if _local(e.tag) in names and (t := e.text)))


def _docx_segments(archive: zipfile.ZipFile) -> list[Segment]:
    names = set(archive.namelist())
    if "word/document.xml" not in names:
        raise IngestError("docx_missing_document")
    root = _xml_root(_member(archive, "word/document.xml"))
    body = next((e for e in root.iter() if _local(e.tag) == "body"), root)
    segments, para, table = [], 0, 0
    for child in body:
        kind = _local(child.tag)
        if kind == "p":
            para += 1
            text = _texts(child, {"t"})
            if text:
                segments.append(Segment(text, {"kind": "paragraph", "paragraph": para}))
        elif kind == "tbl":
            table += 1
            for row_no, row in enumerate(
                    (e for e in child if _local(e.tag) == "tr"), 1):
                cells = [_texts(c, {"t"}) for c in row if _local(c.tag) == "tc"]
                text = " | ".join(c for c in cells if c)
                if text:
                    segments.append(Segment(text, {"kind": "table_row", "table": table,
                                                   "row": row_no}))
    return segments


def _xlsx_segments(archive: zipfile.ZipFile) -> list[Segment]:
    names = set(archive.namelist())
    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
        root = _xml_root(_member(archive, "xl/sharedStrings.xml"))
        shared = [_texts(si, {"t"}) for si in root if _local(si.tag) == "si"]
    sheets: list[tuple[str, str]] = []
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        rels = _xml_root(_member(archive, "xl/_rels/workbook.xml.rels"))
        targets = {e.get("Id"): (e.get("Target") or "") for e in rels}
        book = _xml_root(_member(archive, "xl/workbook.xml"))
        for elem in book.iter():
            if _local(elem.tag) == "sheet":
                rid = next((v for k, v in elem.attrib.items() if _local(k) == "id"), "")
                target = targets.get(rid, "").lstrip("/")
                if target and not target.startswith("xl/"):
                    target = "xl/" + target
                sheets.append((elem.get("name") or "sheet", target))
    if not sheets:
        sheets = [(Path(n).stem, n) for n in sorted(names)
                  if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)]
    segments = []
    for sheet_name, target in sheets:
        if target not in names:
            continue
        root = _xml_root(_member(archive, target))
        pairs = []
        for row in (e for e in root.iter() if _local(e.tag) == "row"):
            cells = []
            for cell in (c for c in row if _local(c.tag) == "c"):
                value = _texts(cell, {"v", "t"})
                if cell.get("t") == "s" and value.isdigit() and int(value) < len(shared):
                    value = shared[int(value)]
                if value:
                    cells.append(f"{cell.get('r', '?')}: {value}")
            if cells:
                n = int(row.get("r") or len(pairs) + 1)
                pairs.append((" | ".join(cells), {"row_start": n, "row_end": n}))
        segments += _group(pairs, "sheet_rows", "row_start", "row_end",
                           {"sheet": sheet_name[:100]})
    return segments


def _pptx_segments(archive: zipfile.ZipFile) -> list[Segment]:
    slides = sorted(
        (n for n in archive.namelist()
         if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
        key=lambda n: int(re.search(r"(\d+)", Path(n).stem).group(1)))
    segments = []
    for slide in slides:
        number = int(re.search(r"(\d+)", Path(slide).stem).group(1))
        root = _xml_root(_member(archive, slide))
        lines = [_texts(p, {"t"}) for p in root.iter() if _local(p.tag) == "p"]
        text = "\n".join(line for line in lines if line)
        if text:
            segments.append(Segment(text, {"kind": "slide", "slide": number}))
    return segments


def _odf_segments(archive: zipfile.ZipFile, suffix: str) -> list[Segment]:
    if "content.xml" not in archive.namelist():
        raise IngestError("odf_missing_content")
    root = _xml_root(_member(archive, "content.xml"))
    segments = []
    if suffix == ".ods":
        for table in (e for e in root.iter() if _local(e.tag) == "table"):
            name = next((v for k, v in table.attrib.items() if _local(k) == "name"), "sheet")
            pairs = []
            for row_no, row in enumerate(
                    (e for e in table.iter() if _local(e.tag) == "table-row"), 1):
                cells = [_texts(c, {"p"}) for c in row
                         if _local(c.tag) in {"table-cell", "covered-table-cell"}]
                text = " | ".join(c for c in cells if c)
                if text:
                    pairs.append((text, {"row_start": row_no, "row_end": row_no}))
            segments += _group(pairs, "sheet_rows", "row_start", "row_end",
                               {"sheet": str(name)[:100]})
        return segments
    para = 0
    for elem in root.iter():
        if _local(elem.tag) in {"p", "h"} and not any(
                _local(c.tag) in {"p", "h"} for c in elem):
            text = _clean("".join(elem.itertext()))
            if text:
                para += 1
                kind = "heading" if _local(elem.tag) == "h" else "paragraph"
                segments.append(Segment(text, {"kind": kind, "paragraph": para}))
    return segments


def _epub_segments(archive: zipfile.ZipFile) -> list[Segment]:
    chapters = sorted(n for n in archive.namelist()
                      if Path(n).suffix.lower() in {".xhtml", ".html", ".htm"})
    segments = []
    for chapter in chapters:
        text, _ = _decode(_member(archive, chapter))
        try:
            segments += _html_segments(text, {"chapter": Path(chapter).name[:100]})
        except IngestError:
            continue
    return segments


def _pdf_segments(raw: bytes) -> list[Segment]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise IngestError("pdf_dependency_missing") from exc
    try:
        reader = PdfReader(io.BytesIO(raw), strict=False)
        if reader.is_encrypted:
            raise IngestError("pdf_encrypted")
        segments = []
        for number, page in enumerate(reader.pages, 1):
            text = _clean(page.extract_text() or "")
            if text:
                segments.append(Segment(text, {"kind": "page", "page": number}))
        return segments
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError("pdf_unparsed") from exc


def _eml_segments(raw: bytes) -> list[Segment]:
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw)
    except Exception as exc:
        raise IngestError("eml_unparsed") from exc
    header = "\n".join(f"{k}: {message[k]}" for k in ("Subject", "From", "To", "Date")
                       if message[k] is not None)
    bodies: list[str] = []
    parts = message.walk() if message.is_multipart() else [message]
    for part in parts:
        if part.get_content_type() == "text/plain":
            try:
                bodies.append(str(part.get_content()))
            except Exception:
                continue
    segments = []
    if header:
        segments.append(Segment(header, {"kind": "email_header"}))
    for body in bodies:
        segments += _text_segments(body, ".txt")
        for segment in segments[1:]:
            segment.locator = {"kind": "email_body", **segment.locator}
    return segments


def extract_document(path: str | Path, raw: bytes) -> IngestedDocument:
    """Extract locator-carrying segments; raise IngestError(reason) if refused."""
    suffix = Path(path).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise IngestError("unsupported_format")
    fmt = suffix.lstrip(".")
    if suffix == ".pdf":
        return _finish(fmt, _pdf_segments(raw))
    if suffix == ".eml":
        return _finish(fmt, _eml_segments(raw))
    if suffix in OFFICE_SUFFIXES:
        archive = _open_zip(raw)
        if suffix == ".docx":
            segments = _docx_segments(archive)
        elif suffix == ".xlsx":
            segments = _xlsx_segments(archive)
        elif suffix == ".pptx":
            segments = _pptx_segments(archive)
        elif suffix == ".epub":
            segments = _epub_segments(archive)
        else:
            segments = _odf_segments(archive, suffix)
        return _finish(fmt, segments)
    text, encoding = _decode(raw)
    warnings: list[str] = []
    if suffix in {".csv", ".tsv"}:
        segments = _csv_segments(text, suffix)
    elif suffix in {".json", ".jsonl", ".ndjson"}:
        segments = _json_segments(text, suffix, warnings)
    elif suffix in {".html", ".htm"}:
        segments = _html_segments(text)
    elif suffix == ".xml":
        segments = _xml_segments(raw)
    else:
        segments = _text_segments(text, suffix)
    for segment in segments:
        segment.locator.setdefault("encoding", encoding)
    return _finish(fmt, segments, warnings)
