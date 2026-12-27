"""Minimal product UI/API for the Aurix workbench (stdlib only).

Read-only HTTP surface over HybridRetriever, bound to 127.0.0.1 by
default: ``GET /`` (search UI), ``GET /api/health`` (index + e5
status), ``GET /api/search?q=...&limit=...`` and ``POST /api/search``
``{"query": ..., "limit": ...}``. No new dependencies, no writes, no
model download: when e5 is absent the UI banner and every response
say BM25-only with the named reasons (fail-closed honest), and strict
mode refuses to start instead of pretending hybrid quality.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from aurix.e5_local import E5Unavailable, build_retriever, probe_e5
from aurix.knowledge import KnowledgeIndex
from aurix.workbench import HybridRetriever

MAX_BODY_BYTES = 16_384

_PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Aurix Workbench</title>
<style>
body{font-family:system-ui,sans-serif;margin:2rem auto;max-width:52rem;
padding:0 1rem;color:#1a1a1a;background:#fafafa}
h1{font-size:1.4rem} .banner{border:1px solid #d97706;background:#fffbeb;
padding:.6rem .9rem;border-radius:.5rem;margin:1rem 0}
.banner.ok{border-color:#15803d;background:#f0fdf4}
form{display:flex;gap:.5rem} input[type=search]{flex:1;padding:.6rem;
font-size:1rem;border:1px solid #bbb;border-radius:.5rem}
button{padding:.6rem 1.1rem;border:0;border-radius:.5rem;background:#1d4ed8;
color:#fff;font-size:1rem;cursor:pointer}
.hit{background:#fff;border:1px solid #e5e5e5;border-radius:.5rem;
padding:.8rem 1rem;margin:.7rem 0} .meta{color:#666;font-size:.82rem}
code{font-size:.8rem} .lim{color:#666;font-size:.85rem;margin-top:1.2rem}
</style></head><body>
<h1>Aurix Workbench</h1>
<div class="banner" id="banner">Verificando motor de busca…</div>
<form id="f"><input type="search" id="q" placeholder="Buscar nas evidências…"
autofocus><button>Buscar</button></form>
<div id="out"></div>
<p class="lim" id="lim"></p>
<script>
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",
">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function health(){const h=await (await fetch("/api/health")).json();
const b=document.getElementById("banner");const e=h.semantic||{};
if(e.available){b.className="banner ok";b.textContent=
"Busca híbrida BM25 + e5 local ("+e.model+"). Índice: "+h.index.chunks+
" trechos em "+h.index.files+" arquivos.";}
else{b.textContent="Somente BM25 (e5 indisponível): "+
(e.reasons||[]).join("; ")+". Índice: "+h.index.chunks+" trechos.";}}
document.getElementById("f").addEventListener("submit",async ev=>{
ev.preventDefault();const q=document.getElementById("q").value;
const r=await (await fetch("/api/search?q="+encodeURIComponent(q))).json();
const out=document.getElementById("out");
if(r.error){out.innerHTML="<p>"+esc(r.error)+"</p>";return;}
out.innerHTML="<p class=meta>modo: "+esc(r.mode)+" · idioma: "+
esc(r.query_lang||"?")+"</p>"+r.hits.map(h=>"<div class=hit>"+
"<div class=meta>#"+h.rank+" · "+esc(h.source)+" · trecho "+h.chunk+
" · evidência "+esc(h.evidence.status)+"</div><p>"+esc(h.content)+
"</p><code>"+esc(h.citation_id)+"</code></div>").join("");
document.getElementById("lim").textContent=r.absent_limitation||"";});
health();
</script></body></html>
"""


def make_handler(retriever: HybridRetriever,
                 index: KnowledgeIndex) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "AurixWorkbench/1"

        def log_message(self, *args: Any) -> None:  # keep stdout clean
            pass

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, payload: dict[str, Any]) -> None:
            self._send(code, json.dumps(payload, ensure_ascii=False)
                       .encode("utf-8"), "application/json; charset=utf-8")

        def _search(self, query: Any, limit: Any) -> None:
            if not isinstance(query, str) or not query.strip():
                self._json(400, {"error": "query must be non-empty text"})
                return
            try:
                limit = int(limit)
            except (TypeError, ValueError):
                self._json(400, {"error": "limit must be an integer"})
                return
            try:
                self._json(200, retriever.search(query, limit=limit))
            except E5Unavailable as exc:  # strict mode, fail-closed
                self._json(503, {"error": str(exc), "semantic": exc.status})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                self._send(200, _PAGE.encode("utf-8"),
                           "text/html; charset=utf-8")
            elif parsed.path == "/api/health":
                self._json(200, {"status": "ok", "index": index.stats(),
                                 "semantic": retriever.semantic_status()})
            elif parsed.path == "/api/search":
                params = parse_qs(parsed.query)
                self._search((params.get("q") or [""])[0],
                             (params.get("limit") or ["5"])[0])
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/api/search":
                self._json(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if not 0 < length <= MAX_BODY_BYTES:
                self._json(413, {"error": "body must be 1..16384 bytes"})
                return
            try:
                payload = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeDecodeError):
                self._json(400, {"error": "body must be JSON"})
                return
            if not isinstance(payload, dict):
                self._json(400, {"error": "body must be a JSON object"})
                return
            self._search(payload.get("query"), payload.get("limit", 5))

    return Handler


def make_server(index: KnowledgeIndex, retriever: HybridRetriever, *,
                host: str = "127.0.0.1", port: int = 8765
                ) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(retriever, index))


def serve(*, workspace: str | Path = ".", host: str = "127.0.0.1",
          port: int = 8765, corpus_lang: str | None = None,
          model_dir: str | Path | None = None,
          strict_e5: bool = False) -> None:
    """Start the workbench UI/API; strict_e5 refuses without local e5."""
    root = Path(workspace).expanduser().resolve()
    index = KnowledgeIndex(root / ".aurix" / "knowledge.db")
    retriever = build_retriever(index, corpus_lang=corpus_lang,
                                model_dir=model_dir, strict_e5=strict_e5)
    status = retriever.semantic_status()
    mode = "híbrida BM25+e5" if status.get("available") else (
        "BM25-only (e5 indisponível: "
        + "; ".join(status.get("reasons", [])) + ")")
    server = make_server(index, retriever, host=host, port=port)
    print(f"Aurix Workbench em http://{host}:{server.server_address[1]}"
          f" — busca {mode}; índice {index.stats()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


__all__ = ["make_handler", "make_server", "serve", "probe_e5"]
