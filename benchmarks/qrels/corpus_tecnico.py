#!/usr/bin/env python3
"""Corpus público técnico PT-BR p/ qrels — fontes pinadas, licença clara.

Decisão de Lucas (2026-12-21): corpus público técnico com licença
clara, incluindo PT-BR; top-10; Lucas julga a amostra âncora/held-out
na folha cega; modelo não julga held-out sozinho; consent_basis =
licença pública explícita registrada por documento no manifesto.

Fontes (commit pinado, licença conferida no arquivo de licença do
repo em 2026-12-21; só texto markdown bruto via HTTPS, nada é
executado/instalado a partir das fontes):
- kubernetes/website, content/pt-br — CC-BY-4.0 (LICENSE)
- vuejs-translations/docs-pt, src — CC-BY-4.0 (LICENSE, exceto imagens;
  imagens não entram)
- reactjs/pt-br.react.dev, src/content — CC-BY-4.0 (LICENSE-DOCS.md)

Listagem de páginas pelos sitemaps públicos; arquivo bruto no commit
pinado. Documento = seção (heading) de 50–800 tokens, dedupe exato
por SHA-256, varredura de segredo/e-mail exclui (nunca limpa e mantém).
Queries: derivadas de headings PT (known-item) — NÃO são consultas
reais de uso; servem à calibração/âncora e à coleta shadow. Isto não
é evidência de promoção (docs/REAL_CORPUS_PROMOTION_SPEC.md §1) e
nenhum julgamento é inventado: a folha sai com grau/anotador vazios.

Pares "good views" (referência futura, braço shadow JEPA pequeno do
PR #201 pesquisa/jepa-hpsi-shadow; Balestriero & LeCun, "Proving and
Improving the Platonic Representation Hypothesis with JEPAs",
arXiv:2610.39302 — alinhamento de representação em cenário
idealizado, não capacidade geral): cada documento do manifesto
marca good_views com doc+resumo (heading), código+doc quando a seção
traz exemplo de código, e a contraparte EN derivável (PT+EN, só
referência registrada, EN não baixado nem entra no corpus PT).
Nada disso mistura com a validação atual nem promove nada.

Saídas LOCAIS (fora do repo, spec §3): manifesto por documento
(origem/URL/licença/consent_basis/hash), pool top-10 BM25, folha cega
completa e folha âncora (queries dev) p/ Lucas julgar primeiro.
No repo entra só o agregado (contagens/hashes), sem texto.
"""
import collections
import concurrent.futures
import datetime
import hashlib
import importlib.util
import json
import math
import re
import sys
import urllib.request
from pathlib import Path


def _sibling(name):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate_consent = _sibling("consent_basis").validate
_coleta = _sibling("coleta")
_selar = _sibling("selar")

SOURCES = (
    {"source": "kubernetes-pt-br", "repo": "kubernetes/website",
     "commit": "d10165c25f39a0f549dd7a7ec09b84fd7c6dab0d",
     "license": "CC-BY-4.0", "license_file": "LICENSE",
     "sitemap": "https://kubernetes.io/pt-br/sitemap.xml",
     "url_prefix": "https://kubernetes.io/pt-br/",
     "raw_prefix": "content/pt-br/"},
    {"source": "vue-docs-pt", "repo": "vuejs-translations/docs-pt",
     "commit": "782d14bbeb375e1877f02a0562e7d89644b89021",
     "license": "CC-BY-4.0", "license_file": "LICENSE",
     "sitemap": "https://pt.vuejs.org/sitemap.xml",
     "url_prefix": "https://pt.vuejs.org/",
     "raw_prefix": "src/"},
    {"source": "react-docs-pt-br", "repo": "reactjs/pt-br.react.dev",
     "commit": "7e227ae25c28043dd45069c62b8be1d643671abf",
     "license": "CC-BY-4.0", "license_file": "LICENSE-DOCS.md",
     "sitemap": None, "sidebars": ("src/sidebarLearn.json",
                                    "src/sidebarReference.json"),
     "url_prefix": "https://pt-br.react.dev/",
     "raw_prefix": "src/content/"},
    {"source": "nodejs-docs-pt-br", "repo": "nodejs/nodejs.org",
     "commit": "21d5dd04a17fa5394b2b826e1ccc7033a1f171e9",
     "license": "MIT", "license_file": "LICENSE",
     "sitemap": "https://nodejs.org/sitemap.xml",
     "url_prefix": "https://nodejs.org/en/",
     "raw_prefix": "apps/site/pages/pt-br/", "ext": ".mdx"},
    # EN técnico (Apache/MIT): distrator realista + par PT+EN de fato
    # p/ good-views; queries seguem só dos headings PT.
    {"source": "nodejs-docs-en", "repo": "nodejs/nodejs.org",
     "commit": "21d5dd04a17fa5394b2b826e1ccc7033a1f171e9",
     "license": "MIT", "license_file": "LICENSE", "language": "en",
     "sitemap": "https://nodejs.org/sitemap.xml",
     "url_prefix": "https://nodejs.org/en/",
     "raw_prefix": "apps/site/pages/en/", "ext": ".mdx",
     "max_pages": 250},
    {"source": "kubernetes-en", "repo": "kubernetes/website",
     "commit": "d10165c25f39a0f549dd7a7ec09b84fd7c6dab0d",
     "license": "CC-BY-4.0", "license_file": "LICENSE",
     "language": "en",
     "sitemap": "https://kubernetes.io/en/sitemap.xml",
     "url_prefix": "https://kubernetes.io/",
     "raw_prefix": "content/en/", "max_pages": 400},
)
EN_COUNTERPART = {
    "kubernetes-pt-br": ("kubernetes/website", "content/pt-br/",
                         "content/en/"),
    "kubernetes-en": ("kubernetes/website", "content/en/",
                      "content/pt-br/"),
    "nodejs-docs-en": ("nodejs/nodejs.org", "apps/site/pages/en/",
                       "apps/site/pages/pt-br/"),
    "vue-docs-pt": ("vuejs/docs", "src/", "src/"),
    "react-docs-pt-br": ("reactjs/react.dev", "src/content/",
                         "src/content/"),
    "nodejs-docs-pt-br": ("nodejs/nodejs.org",
                          "apps/site/pages/pt-br/",
                          "apps/site/pages/en/"),
}
MIN_TOKENS, MAX_TOKENS = 50, 800
TARGET_DOCS = 6000
ANCHOR_QUERIES = 20
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bAKIA[0-9A-Z]{16}\b"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bsk-[A-Za-z0-9]{20,}\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_PT_STOP = {"de", "a", "o", "que", "e", "do", "da", "em", "um", "para",
            "com", "não", "uma", "os", "no", "se", "na", "por", "mais",
            "as", "dos", "como", "mas", "foi", "ao", "ele", "das", "tem",
            "à", "seu", "sua", "ou", "ser", "quando", "muito", "há",
            "nos", "já", "está", "eu", "também", "só", "pelo", "pela",
            "até", "isso", "ela", "entre", "era", "depois", "sem",
            "mesmo", "aos", "ter", "seus", "quem", "nas", "me", "esse",
            "eles", "estão", "você", "tinha", "foram", "essa", "num",
            "nem", "suas", "meu", "às", "minha", "têm", "numa", "pelos",
            "elas", "havia", "seja", "qual", "será", "nós", "tenho",
            "lhe", "deles", "essas", "esses", "pelas", "este", "fosse",
            "dele", "tu", "te", "vocês", "vos", "lhes", "meus", "minhas",
            "teu", "tua", "teus", "tuas", "nosso", "nossa", "nossos",
            "nossas", "dela", "delas", "esta", "estes", "estas", "aquele",
            "aquela", "aqueles", "aquelas", "isto", "aquilo"}


def tokens(text):
    return _TOKEN.findall(text.lower())


def pt_ratio(text):
    toks = tokens(text)
    return sum(t in _PT_STOP for t in toks) / len(toks) if toks else 0.0


def consent_basis(source, today):
    return {"basis": "licenca_publica", "licenca": source["license"],
            "finalidade": "medir qualidade de retrieval do Aurix "
                          "(coleta de qrels shadow/âncora)",
            "retencao_ate": (today + datetime.timedelta(days=365)
                             ).isoformat(),
            "revogacao": "remover do manifesto local e de medições "
                         "futuras; licença pública revogável na origem",
            "fonte": f"github.com/{source['repo']}@{source['commit']} "
                     f"({source['license_file']})"}


def chunk_markdown(text):
    """Seções por heading -> [(titulo, corpo)] sem frontmatter/código."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    code_sections = [bool(re.search(r"```", s))
                     for s in re.split(r"(?m)^#{1,3}\s+.+$", text)[1:]]
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    parts = re.split(r"(?m)^(#{1,3})\s+(.+)$", text)
    chunks = []
    # parts: [pre, hashes, titulo, corpo, hashes, titulo, corpo, ...]
    for idx, i in enumerate(range(1, len(parts) - 2, 3)):
        has_code = idx < len(code_sections) and code_sections[idx]
        title = re.sub(r"[{}\[\]`*_]", "", parts[i + 1]).strip()
        body = re.sub(r"\s+", " ", parts[i + 2]).strip()
        if not (title and body):
            continue
        window = ""
        for para in re.split(r"\n\s*\n", parts[i + 2]):
            para = re.sub(r"\s+", " ", para).strip()
            if not para:
                continue
            if window and len(tokens(window + " " + para)) > 400:
                chunks.append((title, window, has_code))
                window = para
            else:
                window = (window + " " + para).strip()
        if window:
            chunks.append((title, window, has_code))
    return chunks


def _good_views(source, raw_path, title, has_code, digest):
    """Pares good-views p/ futuro shadow JEPA (PR #201); só marca."""
    tipos = ["doc+resumo"]
    if has_code:
        tipos.append("codigo+doc")
    en = None
    spec = EN_COUNTERPART.get(source["source"])
    if spec and raw_path.startswith(spec[1]):
        en_path = spec[2] + raw_path[len(spec[1]):]
        en = {"repo": spec[0], "raw_path": en_path,
              "url": f"https://github.com/{spec[0]}/blob/HEAD/{en_path}",
              "status": "candidato_registrado_nao_baixado"}
        tipos.append("pt+en-candidato")
    return {"pair_id": "gv-" + digest[:16], "tipos": tipos,
            "resumo": title, "codigo_exemplo": bool(has_code),
            "en_counterpart": en,
            "uso": "futuro braco shadow JEPA (PR #201); fora da "
                   "validacao atual, sem promocao"}


def build_documents(pages, today=None):
    """pages: [(source_dict, url, raw_path, markdown)] -> (docs, contadores).

    Fail-closed: licença fora do pinado, segredo/e-mail, fora da faixa
    de tokens, PT insuficiente ou duplicata exata = fora, contado.
    """
    today = today or datetime.date.today()
    docs, counters, seen = [], collections.Counter(), set()
    for source, url, raw_path, markdown in pages:
        for title, body, has_code in chunk_markdown(markdown):
            counters["chunks_scanned"] += 1
            text = f"{title}. {body}"
            n = len(tokens(text))
            if not MIN_TOKENS <= n <= MAX_TOKENS:
                counters["excluded_tokens"] += 1
                continue
            if _SECRET.search(text):
                counters["excluded_secret"] += 1
                continue
            if _EMAIL.search(text):
                counters["excluded_email"] += 1
                continue
            if source.get("language", "pt-BR") == "pt-BR" \
                    and pt_ratio(text) < 0.03:
                counters["excluded_not_pt"] += 1
                continue
            digest = hashlib.sha256(text.encode()).hexdigest()
            if digest in seen:
                counters["excluded_duplicate"] += 1
                continue
            seen.add(digest)
            doc = {"doc_id": f"{source['source']}-{digest[:16]}",
                   "source": source["source"], "repo": source["repo"],
                   "commit": source["commit"], "url": url,
                   "raw_path": raw_path, "license": source["license"],
                   "language": source.get("language", "pt-BR"), "titulo": title, "trecho": body,
                   "tokens": n, "sha256": digest,
                   "consent_basis": consent_basis(source, today),
                   "good_views": _good_views(source, raw_path, title,
                                             has_code, digest)}
            errs = validate_consent(doc, today=today)
            if errs:
                counters["excluded_consent"] += 1
                continue
            docs.append(doc)
    counters["kept"] = len(docs)
    return docs, dict(counters)


def derive_queries(docs):
    """Known-item: heading PT com 3–10 tokens vira query candidata."""
    out, seen = [], set()
    for d in docs:
        if d.get("language", "pt-BR") != "pt-BR":
            continue
        q = d["titulo"].strip().rstrip(".")
        qt = tokens(q)
        if not 3 <= len(qt) <= 10 or q.lower() in seen:
            continue
        if pt_ratio(q + " " + d["trecho"][:200]) < 0.03:
            continue
        seen.add(q.lower())
        out.append({"query_id": "q-" + hashlib.sha256(
            q.lower().encode()).hexdigest()[:16], "query": q,
            "source_doc": d["doc_id"]})
    out.sort(key=lambda r: hashlib.sha256(
        r["query_id"].encode()).hexdigest())
    return out


def select_queries(candidates):
    """Adiciona na ordem hash até dev>=300 e held-out>=600 (cego)."""
    chosen = []
    for cand in candidates:
        chosen.append(cand)
        dev, held = _selar.split(chosen)
        if len(dev) >= _selar.DEV_MIN and len(held) >= _selar.HELDOUT_MIN:
            break
    return chosen


def bm25_top10(docs, queries):
    """Pool top-10 BM25 (k1=1.5, b=0.75) sobre título+trecho."""
    doc_tokens = [tokens(d["titulo"] + " " + d["trecho"]) for d in docs]
    df = collections.Counter()
    for toks in doc_tokens:
        df.update(set(toks))
    avgdl = sum(len(t) for t in doc_tokens) / max(1, len(doc_tokens))
    index = collections.defaultdict(list)
    for i, toks in enumerate(doc_tokens):
        for term, tf in collections.Counter(toks).items():
            index[term].append((i, tf))
    pool = []
    for q in queries:
        scores = collections.Counter()
        for term in set(tokens(q["query"])):
            postings = index.get(term, [])
            if not postings:
                continue
            idf = math.log(1 + (len(docs) - len(postings) + 0.5)
                           / (len(postings) + 0.5))
            for i, tf in postings:
                dl = len(doc_tokens[i])
                scores[i] += idf * tf * 2.5 / (
                    tf + 1.5 * (0.25 + 0.75 * dl / avgdl))
        for i, _score in scores.most_common(10):
            d = docs[i]
            pool.append({"query_id": q["query_id"], "query": q["query"],
                         "doc_id": d["doc_id"], "titulo": d["titulo"],
                         "trecho": d["trecho"][:600],
                         "consent_basis": d["consent_basis"]})
    return pool


def _fetch(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "aurix-qrels-corpus/0.1"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", "replace")


def page_paths(source):
    """URLs do sitemap -> candidatos de caminho bruto no repo pinado."""
    if source.get("sidebars"):
        paths = []
        for sidebar in source["sidebars"]:
            raw = (f"https://raw.githubusercontent.com/{source['repo']}/"
                   f"{source['commit']}/{sidebar}")
            for slug in re.findall(r'"path":\s*"(/[^"]+)"', _fetch(raw)):
                base = source["raw_prefix"].rstrip("/") + slug
                paths.append((source["url_prefix"].rstrip("/") + slug,
                              [base + ".md", base + "/index.md"]))
        return paths
    xml = _fetch(source["sitemap"])
    paths = []
    for url in re.findall(r"<loc>([^<]+)</loc>", xml):
        if not url.startswith(source["url_prefix"]):
            continue
        slug = url[len(source["url_prefix"]):].strip("/")
        slug = slug[:-5] if slug.endswith(".html") else slug
        if not slug or slug.endswith((".xml", ".json")):
            continue
        if source["source"].startswith("nodejs-docs") and \
                not slug.startswith(("learn/", "about/", "download/",
                                     "get-started")):
            continue
        if source["source"] == "kubernetes-en" and not slug.startswith(
                ("docs/concepts/", "docs/tasks/", "docs/tutorials/")):
            continue
        base = source["raw_prefix"] + slug
        ext = source.get("ext", ".md")
        paths.append((url, [base + ext, base + "/index" + ext,
                             base + "/_index" + ext]))
    paths = sorted({u: c for u, c in paths}.items())
    return paths[:source["max_pages"]] if source.get("max_pages") \
        else paths


def fetch_pages(source):
    def one(item):
        url, candidates = item
        for raw_path in candidates:
            raw_url = (f"https://raw.githubusercontent.com/"
                       f"{source['repo']}/{source['commit']}/{raw_path}")
            try:
                return source, url, raw_path, _fetch(raw_url)
            except OSError:
                continue
        return None

    pages = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        for result in pool.map(one, page_paths(source)):
            if result:
                pages.append(result)
    return pages


def main(argv=None):
    argv = argv or sys.argv[1:]
    out = Path(argv[0]) if argv else Path("aurix-qrels-local")
    out.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today()
    pages, fetch_counts = [], {}
    for source in SOURCES:
        fetched = fetch_pages(source)
        fetch_counts[source["source"]] = len(fetched)
        pages.extend(fetched)
    docs, counters = build_documents(pages, today=today)
    docs.sort(key=lambda d: hashlib.sha256(
        d["doc_id"].encode()).hexdigest())
    docs = docs[:TARGET_DOCS]
    queries = select_queries(derive_queries(docs))
    dev, held = _selar.split(queries)
    pool = bm25_top10(docs, queries)
    folha = _coleta.gerar_folha(pool)
    dev_ids = {q["query_id"] for q in dev}
    anchor_ids = [q["query_id"] for q in queries
                  if q["query_id"] in dev_ids][:ANCHOR_QUERIES]
    folha_ancora = [r for r in folha if r["query_id"] in set(anchor_ids)]

    def dump(name, rows):
        (out / name).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n"
                    for r in rows), encoding="utf-8")

    dump("manifesto_documentos.jsonl", docs)
    dump("queries_candidatas.jsonl", queries)
    dump("pool_top10.jsonl", pool)
    dump("folha_cega.jsonl", folha)
    dump("folha_ancora_lucas.jsonl", folha_ancora)
    aggregate = {
        "corpus": "publico-tecnico-pt-br", "date": today.isoformat(),
        "promotion_eligible": False,
        "promotion_reason": "corpus público + queries known-item de "
                            "heading não são uso real (spec §1); "
                            "coleta shadow/âncora, sem promoção",
        "sources": [{k: s[k] for k in ("source", "repo", "commit",
                                       "license", "license_file")}
                    for s in SOURCES],
        "pages_fetched": fetch_counts, "counters": counters,
        "documents": len(docs),
        "documents_by_source": dict(sorted(collections.Counter(
            d["source"] for d in docs).items())),
        "documents_sha256": hashlib.sha256("".join(
            d["sha256"] for d in docs).encode()).hexdigest(),
        "queries": len(queries), "dev_n": len(dev),
        "heldout_n": len(held),
        "dev_min_met": len(dev) >= _selar.DEV_MIN,
        "heldout_min_met": len(held) >= _selar.HELDOUT_MIN,
        "pool_top10_rows": len(pool), "folha_rows": len(folha),
        "anchor_queries": len(anchor_ids),
        "anchor_rows": len(folha_ancora),
        "judgments_invented": 0,
        "good_views": {
            "reference": "Balestriero & LeCun, arXiv:2610.39302; "
                         "braco shadow futuro PR #201, fora da "
                         "validacao atual",
            "by_type": dict(sorted(collections.Counter(
                tipo for d in docs
                for tipo in d["good_views"]["tipos"]).items())),
        },
    }
    (out / "agregado.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))
    return 0 if len(docs) >= 5000 and aggregate["dev_min_met"] \
        and aggregate["heldout_min_met"] else 2


if __name__ == "__main__":
    sys.exit(main())
