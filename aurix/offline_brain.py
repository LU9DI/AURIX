"""Cerebro offline + bracos online (visao Lucas, 2026-12-14).

O cerebro mora no aparelho: modelo local (provedores existentes,
sem API paga por padrao), indice/cache semantico local e busca
local agregada respondem sem rede -- "modo aviao inteligente":
internet sob demanda, so quando o local nao sabe. Os bracos
(ferramentas, MCP, busca/fetch online) sao ativados sob demanda,
nunca por padrao, e nada sai sem sanitizacao de privacidade antes:
consulta com dado sensivel e redigida ou bloqueada ANTES de
qualquer braco online ver a consulta. O que o braco traz passa por
extrator limpo (HTML -> texto, sem script/nav, instrucao embutida
removida) e e aprendido no cache/indice local com proveniencia,
para a proxima vez responder offline.

Honestidade de escopo: cache "semantico" aqui e TF-IDF/cosseno
lexical local (sem download de embeddings); extrator e stdlib;
braco MCP e interface para servidor explicitamente configurado pelo
operador (nenhum processo e lancado por este modulo); nenhum
download e feito aqui -- baixar modelo/ferramenta exige verificacao
de vulnerabilidade (fonte oficial, hash, formato seguro, scan)
antes de usar, como regra do projeto. Sem credencial em cache,
consulta ou aprendizado.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import math
import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from typing import Any, Callable

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_STOP = {"a", "o", "e", "de", "do", "da", "em", "no", "na", "que",
         "para", "com", "um", "uma", "os", "as", "dos", "das",
         "the", "of", "to", "in", "is", "and", "for", "on", "how",
         "what", "como", "qual", "quais", "por", "se", "ao"}


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return [t for t in _TOKEN_RE.findall(folded.lower())
            if t not in _STOP and len(t) > 1]


# -- sanitizacao de privacidade (antes de qualquer saida) -------------
_PATTERNS: list[tuple[str, re.Pattern[str], bool]] = [
    # (rotulo, padrao, bloqueia_saida) -- credencial nunca sai nem
    # redigida: a consulta inteira e bloqueada.
    ("credencial", re.compile(
        r"(?i)\b(password|passwd|senha|token|secret|api[_-]?key|"
        r"authorization)\b\s*(?:[:=]|\bé\b|\bis\b)\s*"
        r"(?!(?:required|invalid|expired|wrong|incorrect|reset|"
        r"recovery|policy|manager|obrigat\w+|inv[aá]lid\w+|"
        r"expirad\w+|errad\w+)\b)\S+"), True),
    ("credencial", re.compile(
        r"\b(sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}|"
        r"github_pat_[A-Za-z0-9_]{8,}|xox[baprs]-[A-Za-z0-9-]{8,}|"
        r"AIza[A-Za-z0-9_-]{10,}|glpat-[A-Za-z0-9_-]{8,}|"
        r"AKIA[A-Z0-9]{12,})\b"), True),
    ("credencial", re.compile(
        r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), True),
    ("credencial", re.compile(
        r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\."
        r"[A-Za-z0-9_-]{8,}\b"), True),
    ("credencial", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), True),
    # "senha e X" / "password is X" / rotulo + valor longo misto
    # (ex.: base64 colado depois de "senha em base64 ..."). Valor
    # exige letra+digito p/ nao bloquear "token authentication".
    ("credencial", re.compile(
        r"(?i)\b(password|passwd|senha|token|secret|api[_-]?key|"
        r"chave)\b[^.\n]{0,24}?"
        r"(?=[A-Za-z0-9+/=_-]*\d)(?=[A-Za-z0-9+/=_-]*[A-Za-z])"
        r"[A-Za-z0-9+/=_-]{8,}"), True),
    # Antes do email: senao a senha da URL e redigida como parte
    # local de email e o bloqueio nunca dispara (usuario vaza).
    ("url_credencial", re.compile(r"https?://[^\s/@]+:[^\s/@]+@\S+"),
     True),
    # Local/dominio com pontos espacados ("joao . silva @
    # exemplo . com") redige inteiro: fragmento nao persiste.
    # Quantificadores limitados (local <=64 RFC, rotulo <=63):
    # sem limite, palavra gigante sem @ fazia backtracking
    # quadratico (20k chars = dezenas de segundos, DoS via
    # sanitize_content/learn de 100k).
    ("email", re.compile(
        r"[\w+-]{1,64}+(?:\s*\.\s*[\w+-]{1,64}+){0,8}\s*@\s*"
        r"[\w-]{1,63}+(?:\s*\.\s*[\w-]{1,63}+)+"), False),
    ("cpf", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), False),
    ("cnpj", re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"),
     False),
    ("cartao", re.compile(r"\b(?:\d[ -]?){13,19}\b"), False),
    ("telefone", re.compile(
        r"(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\d{4}[- ]\d{4}\b"), False),
]


# Hex longo cru: segredo hex e' indistinguivel de SHA publico pelo
# valor, mas nao pelo contexto. Redige por padrao (consulta sai sem
# ele, nao bloqueia); preserva so com contexto publico explicito e
# comprimento compativel (git/commit/sha1=40, sha256/checksum=64,
# md5=32, sha512=128). "hash <hex>" generico NAO preserva.
_HEX_RE = re.compile(
    r"\b(?:0x)?[0-9a-fA-F]{32,}\b"
    r"|(?:[0-9a-fA-F]{2}[:-]){15,}[0-9a-fA-F]{2}\b")
_HEX_PUBLIC = [(re.compile(r"(?i)\b(git|commit|sha-?1)\b"), {40}),
               (re.compile(r"(?i)\b(sha-?256|checksum)\b"), {64}),
               (re.compile(r"(?i)\bmd5\b"), {32}),
               (re.compile(r"(?i)\bsha-?512\b"), {128})]


def _redact_long_hex(text: str) -> tuple[str, int]:
    redacted = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal redacted
        value = match.group(0)
        digits = re.sub(r"[^0-9a-fA-F]", "", value.removeprefix("0x"))
        context = text[max(0, match.start() - 32):match.start()]
        if ":" not in value and "-" not in value and any(
                pattern.search(context) and len(digits) in lengths
                for pattern, lengths in _HEX_PUBLIC):
            return value
        redacted += 1
        return "[redigido]"

    return _HEX_RE.sub(repl, text), redacted


# -- ofuscacao de codificacao/Unicode ----------------------------------
# Os padroes acima casam texto "cru": fullwidth (ｐａｓｓｗｏｒｄ＝),
# homoglifo cirilico/grego, marca combinante partindo o rotulo,
# entidade HTML (joao&#64;...), percent-encoding (%70assword=) e
# letras espacadas/pontuadas (p a s s w o r d =) passavam inteiros
# p/ o braco/cache/host, que decodifica/normaliza do outro lado.
# Defesa fail-closed: alem da passada crua (redige/bloqueia como
# antes), uma copia normalizada SO p/ deteccao e' varrida com os
# mesmos padroes/termos; achado que a passada crua nao viu (contagem
# por rotulo maior) bloqueia tudo sem eco -- sem mapear spans de
# volta p/ redigir o ofuscado. Texto benigno nao muda: o que sai e'
# sempre o resultado da passada crua.
_HOMOGLYPHS = str.maketrans({
    # cirilico -> latino visualmente identico
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y",
    "х": "x", "і": "i", "ј": "j", "ѕ": "s", "һ": "h", "ԁ": "d",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H",
    "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I",
    "Ј": "J", "Ѕ": "S",
    # grego -> latino
    "α": "a", "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "χ": "x",
    "ι": "i", "κ": "k", "ν": "v", "Α": "A", "Β": "B", "Ε": "E",
    "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O",
    "Ρ": "P", "Τ": "T", "Χ": "X", "Ζ": "Z",
})
_PCT_RE = re.compile(r"%([0-9a-fA-F]{2})")


def _pct_decode(text: str) -> str:
    raw = bytearray()
    pos = 0
    for match in _PCT_RE.finditer(text):
        raw += text[pos:match.start()].encode()
        raw.append(int(match.group(1), 16))
        pos = match.end()
    raw += text[pos:].encode()
    return raw.decode("utf-8", errors="replace")


def _fold(text: str) -> str:
    """NFKC + sem Cf/marcas combinantes + homoglifos + sem acento."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text
                   if unicodedata.category(c) != "Cf")
    text = text.translate(_HOMOGLYPHS)
    return "".join(
        c for c in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(c))


def _detection_copies(text: str) -> list[str]:
    decoded = text
    for _ in range(3):  # dupla codificacao (%252f, &#37;33;...)
        nxt = _pct_decode(html.unescape(decoded))
        if nxt == decoded:
            break
        decoded = nxt
    folded = _fold(decoded)
    copies = [folded]
    # Letras isoladas espacadas/pontuadas: "p a s s w o r d = x",
    # "j.o.a.o@exemplo.com" -- junta so entre letras isoladas.
    joined = folded
    for _ in range(64):
        nxt = re.sub(r"(?<=\b\w)[ .](?=\w\b)", "", joined)
        if nxt == joined:
            break
        joined = nxt
    if joined != folded:
        copies.append(joined)
    return copies


# Variantes acentuadas por letra-base (Latin-1 + Extended-A), p/
# termo privado casar com/sem acento na passada crua e redigir
# (em vez de so bloquear na deteccao): "Jose Almeida" e
# "JOSÉ  ALMEIDA"/"José-Almeida" sao o mesmo termo privado.
_ACCENT_VARIANTS: dict[str, str] = {}
for _code in range(0xC0, 0x250):
    _ch = chr(_code)
    _base = _fold(_ch)
    if len(_base) == 1 and _base.isalpha() and _base != _ch:
        _ACCENT_VARIANTS.setdefault(_base.lower(), "")
        _ACCENT_VARIANTS[_base.lower()] += _ch


def _term_pattern(term: str) -> re.Pattern[str]:
    parts = []
    for char in term:
        if char in " \t-_":
            parts.append(r"[\s\-_]+")
            continue
        variants = _ACCENT_VARIANTS.get(_fold(char).lower(), "")
        if variants and char.isalpha():
            parts.append("[" + re.escape(_fold(char)) +
                         re.escape(variants) + "]")
        else:
            parts.append(re.escape(char))
        parts.append(r"[\u0300-\u036f]*")  # marca combinante
    return re.compile("".join(parts), re.IGNORECASE)


class PrivacySanitizer:
    """Redige/bloqueia dado sensivel antes de consulta sair.

    ``private_terms``: termos do usuario (nome, empresa, codinomes)
    que nunca saem. Padrao != garantia absoluta: e defesa em
    profundidade medida em fixture, nao prova sobre texto livre.
    """

    def __init__(self, private_terms: list[str] | None = None) -> None:
        self.private_terms = [t for t in (private_terms or []) if t]

    def _scan(self, text: str) -> tuple[str, set[str], bool,
                                         dict[str, int]]:
        # Format chars (zero-width etc.) nao podem partir um segredo
        # p/ escapar dos padroes; removidos antes de qualquer match.
        clean = "".join(c for c in text
                        if unicodedata.category(c) != "Cf")
        found, blocked, counts = set(), False, {}
        for term in self.private_terms:
            pattern = _term_pattern(term)
            hits = len(pattern.findall(clean))
            if hits:
                found.add("termo_privado")
                counts["termo_privado"] = \
                    counts.get("termo_privado", 0) + hits
                clean = pattern.sub("[redigido]", clean)
        for label, pattern, blocks in _PATTERNS:
            hits = len(pattern.findall(clean))
            if hits:
                found.add(label)
                counts[label] = counts.get(label, 0) + hits
                blocked = blocked or blocks
                clean = pattern.sub("[redigido]", clean)
        clean, hex_redacted = _redact_long_hex(clean)
        if hex_redacted:
            found.add("hex_longo")
            counts["hex_longo"] = hex_redacted
        return clean, found, blocked, counts

    def _clean(self, text: str) -> tuple[str, set[str], bool]:
        clean, found, blocked, counts = self._scan(text)
        if not blocked:
            # Copia normalizada so p/ deteccao (ver _detection_
            # copies): ofuscado que a passada crua nao viu --
            # inclusive 2a ocorrencia do mesmo rotulo ao lado de
            # uma crua ja redigida -- bloqueia tudo sem eco.
            for copy in _detection_copies(text):
                _, _, _, seen = self._scan(copy)
                excess = {label for label, hits in seen.items()
                          if hits > counts.get(label, 0)}
                if excess:
                    found |= excess
                    blocked = True
                    break
        return clean, found, blocked

    def sanitize(self, query: str) -> dict[str, Any]:
        if not isinstance(query, str) or len(query) > 2000:
            raise ValueError("query must be text <= 2000 chars")
        clean, found, blocked = self._clean(query)
        clean = re.sub(r"\s+", " ", clean).strip()
        if blocked or not _tokens(clean):
            return {"allowed": False, "query": None,
                    "redactions": sorted(found),
                    "reason": "sensivel_bloqueado" if blocked
                    else "sem_conteudo_publico"}
        return {"allowed": True, "query": clean,
                "redactions": sorted(found), "reason": "ok"}

    def sanitize_content(self, text: str) -> str:
        return self.sanitize_content_report(text)[0]

    def sanitize_content_report(
            self, text: str, *, max_chars: int = 20000
    ) -> tuple[str, list[str]]:
        """Conteudo p/ aprender/persistir/renderizar: mesma
        garantia da consulta, sem colapsar o texto. PII/hex
        longo/termo privado sao redigidos; credencial recusa o
        conteudo inteiro (fail-closed, erro generico sem ecoar
        o segredo). Rotulos de redacao voltam, valores nunca."""
        if not isinstance(text, str) or len(text) > max_chars:
            raise ValueError(
                f"content must be text <= {max_chars} chars")
        clean, found, blocked = self._clean(text)
        if blocked:
            raise ValueError(
                "credential-like content never learned")
        return clean, sorted(found)


# -- extrator limpo ----------------------------------------------------
class _Extractor(HTMLParser):
    _BLOCKED = {"script", "style", "noscript", "svg", "iframe",
                "form", "nav", "footer", "header", "button"}
    _BLOCK = {"p", "div", "article", "section", "main", "li",
              "h1", "h2", "h3", "br", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self._BLOCKED:
            self._depth += 1
        elif not self._depth and tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._BLOCKED and self._depth:
            self._depth -= 1

    def handle_data(self, data):
        if not self._depth and data.strip():
            self.parts.append(data.strip())


def extract_clean(raw: str, *, max_chars: int = 20000) -> dict[str, Any]:
    """HTML/texto -> texto limpo, instrucao embutida removida."""
    if not isinstance(raw, str):
        raise ValueError("raw content must be text")
    if "<" in raw and ">" in raw:
        parser = _Extractor()
        parser.feed(raw[:2_000_000])
        text = "\n".join(parser.parts)
    else:
        text = html.unescape(raw)
    text = re.sub(r"[ \t]+", " ", text).strip()[:max_chars]
    from aurix.instruction_guard import sanitize_page_content
    sanitized = sanitize_page_content(text)
    return {"text": sanitized["content"],
            "flagged_instructions": len(sanitized["flagged"])}


# -- cache semantico local (TF-IDF/cosseno, sem download) -------------
class CacheCapacityError(ValueError):
    """Cache cheio: recusa explicita, sem eviccao silenciosa."""


def _resanitize_fields(title: str, body: str, source: str,
                       sanitizer: PrivacySanitizer
                       ) -> tuple[str, str, str, int]:
    """Re-sanitiza (titulo, corpo, fonte) na LEITURA.

    Doc pode ter nascido limpo e virado sensivel depois (termo
    privado novo do operador) ou ter sido plantado fora do learn
    (snapshot de terceiro): PII/termo privado redigem, credencial
    -- inclusive partida entre campos -- recusa tudo sem eco, e
    linha de instrucao embutida sai inteira (so a contagem volta).
    Levanta ValueError generico; quem busca exclui o doc.
    """
    raw = (title, body, source)
    fields = [sanitizer._clean(v) for v in raw]
    joined_raw = "\n".join(raw)
    joined, joined_found, joined_blocked = sanitizer._clean(joined_raw)
    if joined_blocked or any(b for _, _, b in fields) \
            or joined_found - set().union(*(f for _, f, _ in fields)) \
            or joined.count("\n") != joined_raw.count("\n"):
        raise ValueError("credential-like content never read back")
    from aurix.instruction_guard import sanitize_page_content
    guarded = [sanitize_page_content(clean) for clean, _, _ in fields]
    joined_guard = sanitize_page_content(
        "\n".join(clean for clean, _, _ in fields))
    if len(joined_guard["flagged"]) > sum(
            len(g["flagged"]) for g in guarded):
        raise ValueError("embedded instruction split across fields")
    clean_fields = tuple(
        "\n".join(line for line in g["content"].splitlines()
                  if not line.startswith(
                      "[instrucao embutida na pagina ignorada:"))
        for g in guarded)
    return (*clean_fields,
            sum(len(g["flagged"]) for g in guarded))


# Nome publico p/ outros caminhos de leitura do contrato de host
# (search) reusarem EXATAMENTE a mesma re-sanitizacao do ask/
# open_cache, sem duplicar regra nem importar privado.
resanitize_fields = _resanitize_fields


class SemanticCache:
    """Cache local de respostas/conteudo aprendido, com proveniencia
    e TTL. Similaridade lexical TF-IDF: parafrase com vocabulario
    proximo acerta; sinonimo distante pode nao acertar (limite dito).
    """

    def __init__(self, *, threshold: float = 0.45,
                 ttl_seconds: int = 7 * 86400,
                 capacity: int = 10000) -> None:
        if type(capacity) is not int or not 1 <= capacity <= 10000:
            raise ValueError("capacity must be an int in 1..10000")
        self.threshold, self.ttl = threshold, ttl_seconds
        self.capacity = capacity
        self._docs: dict[str, dict[str, Any]] = {}
        # Qualidade medida do reuso (contadores de processo; nao
        # persistem no snapshot, resetam no import_state).
        self._stats = {"queries": 0, "hits": 0, "misses": 0,
                       "learned": 0, "invalidated": 0,
                       "feedback_positive": 0,
                       "feedback_negative": 0}

    def learn(self, *, title: str, body: str, source: str,
              now: int,
              sanitizer: PrivacySanitizer | None = None) -> str:
        """Aprende so a forma sanitizada: titulo/corpo/fonte passam
        pelo mesmo sanitizador da consulta/feedback ANTES de
        tokenizar/persistir (PII/hex/termo privado redigidos;
        credencial -- inclusive partida por zero-width ou entre
        campos -- recusa tudo, sem ecoar segredo e sem tocar
        docs/stats). ``sanitizer`` impoe os termos privados do
        usuario; sem ele, o padrao. Limites = os do snapshot,
        p/ tudo que aprende poder ser restaurado."""
        if not all(isinstance(v, str)
                   for v in (title, body, source)) \
                or len(title) > 500 or len(body) > 20000 \
                or len(source) > 200 \
                or type(now) is not int or not 0 <= now <= 2**40:
            raise ValueError("invalid content to learn")
        san = sanitizer or PrivacySanitizer()
        fields = [san._clean(v) for v in (title, body, source)]
        # Segredo partido entre campos (ex.: "senha=" no titulo,
        # valor no corpo; email cruzando a fronteira) nao escapa:
        # a juncao nao pode revelar deteccao nova nem consumir a
        # fronteira numa redacao.
        joined_raw = f"{title}\n{body}\n{source}"
        joined, joined_found, joined_blocked = san._clean(joined_raw)
        if joined_blocked or any(blocked for _, _, blocked in fields) \
                or joined_found - set().union(
                    *(found for _, found, _ in fields)) \
                or joined.count("\n") != joined_raw.count("\n"):
            raise ValueError(
                "credential-like content never learned")
        title, body, source = (clean for clean, _, _ in fields)
        # Instrucao embutida tambem nao aprende: quem chama learn
        # direto (sem extract_clean) ou importa snapshot nao pode
        # plantar ordem p/ o modelo/host reler depois. Mesma
        # remocao do sanitize_content, por campo; ordem partida
        # na fronteira entre campos (hifen) recusa tudo.
        from aurix.instruction_guard import sanitize_page_content
        guarded = [sanitize_page_content(v)
                   for v in (title, body, source)]
        joined_guard = sanitize_page_content(
            f"{title}\n{body}\n{source}")
        if len(joined_guard["flagged"]) > sum(
                len(g["flagged"]) for g in guarded):
            raise ValueError(
                "embedded instruction split across fields")
        # No cache a linha flagada sai inteira (sem placeholder:
        # ele diluiria o TF-IDF e viraria token aprendido).
        title, body, source = (
            "\n".join(line for line in g["content"].splitlines()
                      if not line.startswith(
                          "[instrucao embutida na pagina ignorada:"))
            for g in guarded)
        doc_id = hashlib.sha256(
            f"{source}\x00{title}\x00{body}".encode()).hexdigest()[:16]
        if doc_id not in self._docs \
                and len(self._docs) >= self.capacity:
            raise CacheCapacityError("semantic cache capacity reached")
        if doc_id not in self._docs:
            self._stats["learned"] += 1
        old = self._docs.get(doc_id, {})
        self._docs[doc_id] = {
            "id": doc_id, "title": title, "body": body,
            "source": source, "learned_at": now,
            "tokens": Counter(_tokens(title + " " + body)),
            # Feedback aprendido sobrevive a re-learn do mesmo doc.
            "alias": old.get("alias", Counter()),
            "demoted": old.get("demoted", 0)}
        return doc_id

    def open_doc(self, doc_id: str, *, now: int,
                 sanitizer: PrivacySanitizer | None = None
                 ) -> dict[str, Any] | None:
        """Leitura enderecada de um doc aprendido, RE-sanitizada.

        O doc ja nasceu sanitizado no learn, mas o sanitizer do
        operador pode ter ganho termos privados depois (ou o doc
        veio de snapshot de outro operador): reler nao pode vazar
        o que hoje e privado nem instrucao embutida. Mesma regra
        do learn -- PII/termo privado redigidos, credencial
        (inclusive partida entre campos) recusa tudo sem eco,
        linha de instrucao sai inteira e so a contagem volta.
        Expirado pelo TTL = ausente (mesma frescura da busca);
        leitura nao muta docs/stats nem poda (expire e do host).
        ``id`` endereca o doc guardado; se a re-sanitizacao
        redigiu algo, o conteudo devolvido difere do guardado.
        """
        if not isinstance(doc_id, str) \
                or type(now) is not int or not 0 <= now <= 2**40:
            raise ValueError("invalid cache doc request")
        doc = self._docs.get(doc_id)
        if doc is None or now - doc["learned_at"] > self.ttl:
            return None
        title, body, source, flagged = _resanitize_fields(
            doc["title"], doc["body"], doc["source"],
            sanitizer or PrivacySanitizer())
        return {"id": doc_id, "title": title, "body": body,
                "source": source,
                "learned_at": doc["learned_at"],
                "flagged_count": flagged}

    def list_docs(self, *, now: int, limit: int = 50,
                  offset: int = 0,
                  sanitizer: PrivacySanitizer | None = None
                  ) -> dict[str, Any]:
        """Biblioteca aprendida p/ o host renderizar/gerir.

        Sem corpo (leitura enderecada continua open_cache):
        cache_id/titulo/fonte/learned_at re-sanitizados na
        leitura com o sanitizer atual, mesma regra do
        open_cache sobre os tres campos -- credencial em
        qualquer campo (inclusive partida) exclui o doc da
        listagem sem eco, instrucao embutida so conta em
        flagged_count. Expirado pelo TTL nao lista (mesma
        frescura do open_doc); leitura nao muta docs/stats
        nem poda. Ordem deterministica: learned_at desc,
        id asc no empate; total = listaveis antes da pagina.
        """
        if type(now) is not int or not 0 <= now <= 2**40 \
                or type(limit) is not int \
                or not 1 <= limit <= 100 \
                or type(offset) is not int or offset < 0:
            raise ValueError(
                "now/limit/offset must be ints, limit 1..100, "
                "offset >=0")
        san = sanitizer or PrivacySanitizer()
        listed = []
        for doc in self._docs.values():
            if now - doc["learned_at"] > self.ttl:
                continue
            try:
                title, _, source, flagged = _resanitize_fields(
                    doc["title"], doc["body"], doc["source"], san)
            except ValueError:
                continue
            listed.append({"cache_id": doc["id"], "title": title,
                           "source": source,
                           "learned_at": doc["learned_at"],
                           "flagged_count": flagged})
        listed.sort(key=lambda d: (-d["learned_at"],
                                   d["cache_id"]))
        return {"docs": listed[offset:offset + limit],
                "total": len(listed), "offset": offset,
                "limit": limit}

    def invalidate(self, doc_id: str) -> bool:
        """Remove um doc aprendido (ex.: conteudo errado/revogado).

        Explicito e contado; nao mexe em ordenacao dos restantes.
        """
        if self._docs.pop(doc_id, None) is None:
            return False
        self._stats["invalidated"] += 1
        return True

    def invalidate_source(self, source: str) -> int:
        """Remove tudo aprendido de uma fonte; retorna quantos."""
        stale = [doc_id for doc_id, d in self._docs.items()
                 if d["source"] == source]
        for doc_id in stale:
            del self._docs[doc_id]
        self._stats["invalidated"] += len(stale)
        return len(stale)

    def stats(self) -> dict[str, Any]:
        """Reuso medido: consultas, acertos (>=1 doc), falhas."""
        queries = self._stats["queries"]
        return {**self._stats, "docs": len(self._docs),
                "hit_rate": (round(self._stats["hits"] / queries, 4)
                             if queries else None)}

    def feedback(self, doc_id: str, query: str, *,
                 useful: bool,
                 sanitizer: PrivacySanitizer | None = None) -> bool:
        """Cache que aprende com feedback explicito do usuario.

        Util: tokens da consulta viram alias do doc (limitado:
        <=64 distintos, peso <=3/token), p/ parafrase futura com
        esse vocabulario acertar offline; zera rebaixamento.
        Nao-util: rebaixa o doc (score x0.5 por vez, teto 3) sem
        apagar -- remocao continua explicita (invalidate).
        A consulta e sanitizada ANTES de qualquer aprendizado:
        credencial, PII (email/CPF/CNPJ/cartao/telefone), hex
        longo ou termo privado recusam o feedback inteiro
        (fail-closed, sem ecoar o segredo, sem tocar alias/
        rebaixamento/stats) -- fragmento sensivel nunca vira
        alias nem persiste no snapshot. ``sanitizer`` permite
        ao cerebro/host impor os termos privados do usuario;
        sem ele, vale o sanitizador padrao. Retorna False se o
        doc nao existe; nao inventa aprendizado.
        """
        if type(useful) is not bool or not isinstance(query, str) \
                or len(query) > 2000:
            raise ValueError("useful must be bool, query text <=2000")
        doc = self._docs.get(doc_id)
        if doc is None:
            return False
        if useful:
            verdict = (sanitizer or PrivacySanitizer()).sanitize(
                query)
            if verdict["redactions"] or \
                    verdict["reason"] == "sensivel_bloqueado":
                raise ValueError(
                    "sensitive query never learned as alias")
            alias = doc["alias"]
            for token in _tokens(verdict["query"] or ""):
                # Hex longo (ex.: SHA publico preservado pelo
                # sanitizador) nao e vocabulario: nunca alias,
                # p/ snapshot importado ter a mesma regra.
                if len(token) >= 32 and re.fullmatch(
                        r"[0-9a-f]+", token):
                    continue
                if len(token) <= 40 and token not in doc["tokens"] and (
                        token in alias or len(alias) < 64):
                    alias[token] = min(alias[token] + 1, 3)
            doc["demoted"] = 0
            self._stats["feedback_positive"] += 1
        else:
            doc["demoted"] = min(doc["demoted"] + 1, 3)
            self._stats["feedback_negative"] += 1
        return True

    def search(self, query: str, *, now: int,
               limit: int = 5,
               sanitizer: PrivacySanitizer | None = None
               ) -> list[dict[str, Any]]:
        """Hits RE-sanitizados na leitura (mesma regra do
        open_doc): termo que virou privado depois do learn nao
        vaza na resposta, instrucao plantada nao chega ao
        modelo/host e doc com credencial e excluido inteiro
        (fail-closed por doc, sem eco; os demais respondem).
        Sem ``sanitizer``, vale o padrao (PII/credencial/
        instrucao); o cerebro passa o do operador."""
        self._stats["queries"] += 1
        fresh = [d for d in self._docs.values()
                 if now - d["learned_at"] <= self.ttl]
        if not fresh:
            self._stats["misses"] += 1
            return []
        df: Counter = Counter()
        for doc in fresh:
            df.update(set(doc["tokens"]) | set(doc["alias"]))
        n = len(fresh)

        def vec(tokens: Counter) -> dict[str, float]:
            return {t: (1 + math.log(c)) *
                    math.log(1 + n / (1 + df.get(t, 0)))
                    for t, c in tokens.items()}

        qvec = vec(Counter(_tokens(query)))
        qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
        scored = []
        for doc in fresh:
            dvec = vec(doc["tokens"] + doc["alias"])
            dot = sum(qvec[t] * dvec.get(t, 0.0) for t in qvec)
            dnorm = math.sqrt(sum(v * v for v in dvec.values())) or 1.0
            # Feedback negativo explicito rebaixa (0.5^n, n<=3);
            # positivo zera. Sem feedback, score inalterado.
            score = dot / (qnorm * dnorm) * 0.5 ** doc["demoted"]
            if score >= self.threshold:
                try:
                    title, body, source, flagged = \
                        _resanitize_fields(
                            doc["title"], doc["body"],
                            doc["source"],
                            sanitizer or PrivacySanitizer())
                except ValueError:
                    continue  # credencial plantada: fora, sem eco
                scored.append({"id": doc["id"], "title": title,
                               "body": body, "source": source,
                               "flagged_count": flagged,
                               "score": round(score, 4)})
        results = sorted(scored, key=lambda d: -d["score"])[:limit]
        self._stats["hits" if results else "misses"] += 1
        return results

    def purge_bodies(self, bodies: set[str]) -> int:
        """Remove docs com corpo EXATO em ``bodies`` (copia de
        conteudo revogado/substituido/despinado); diferente fica."""
        stale = [doc_id for doc_id, d in self._docs.items()
                 if d["body"] in bodies]
        for doc_id in stale:
            del self._docs[doc_id]
        return len(stale)

    def expire_sweep(self, *, now: int) -> int:
        """Manutencao explicita: poda doc alem do TTL (invisivel na
        busca, mas ocupava capacidade); retorna quantos sairam."""
        if type(now) is not int or not 0 <= now <= 2**40:
            raise ValueError("now must be an int in 0..2**40")
        stale = [doc_id for doc_id, d in self._docs.items()
                 if now - d["learned_at"] > self.ttl]
        for doc_id in stale:
            del self._docs[doc_id]
        return len(stale)

    def __len__(self) -> int:
        return len(self._docs)

    def export_state(self, *,
                     sanitizer: PrivacySanitizer | None = None
                     ) -> dict[str, Any]:
        """Exporta RE-sanitizado com o sanitizer atual.

        Snapshot e' leitura que persiste fora do processo (host
        guarda p/ restart): termo que virou privado depois do
        learn, PII/instrucao plantada fora do learn e alias de
        feedback com termo hoje privado nao podem sair crus.
        Mesma regra do ask/open_cache: redige, instrucao sai e
        doc com credencial e' EXCLUIDO sem eco. Id recalculado
        sobre a forma exportada p/ o import_state conferir (e
        docs que colidem apos redacao fundem alias/demoted no
        maximo, learned_at no mais fresco). Nao muta o cache.
        """
        san = sanitizer or PrivacySanitizer()
        docs: dict[str, dict[str, Any]] = {}
        for d in sorted(self._docs.values(), key=lambda d: d["id"]):
            try:
                title, body, source, _ = _resanitize_fields(
                    d["title"], d["body"], d["source"], san)
            except ValueError:
                continue
            doc_id = hashlib.sha256(
                f"{source}\x00{title}\x00{body}".encode()
            ).hexdigest()[:16]
            alias = {k: v for k, v in d["alias"].items()
                     if san._clean(k) == (k, set(), False)}
            old = docs.get(doc_id)
            if old is not None:
                alias = {k: max(v, old["alias"].get(k, 0))
                         for k, v in {**old["alias"],
                                      **alias}.items()}
                d = {**d, "learned_at": max(d["learned_at"],
                                            old["learned_at"]),
                     "demoted": max(d["demoted"], old["demoted"])}
            docs[doc_id] = {
                "id": doc_id, "title": title, "body": body,
                "source": source, "learned_at": d["learned_at"],
                "alias": dict(sorted(alias.items())),
                "demoted": d["demoted"]}
        return {"threshold": self.threshold, "ttl_seconds": self.ttl,
                "capacity": self.capacity,
                "docs": [docs[k] for k in sorted(docs)]}

    @classmethod
    def import_state(cls, raw: Any,
                     sanitizer: PrivacySanitizer | None = None
                     ) -> "SemanticCache":
        """Estrito: id recalculado confere, sem credencial, sem dup."""
        if not isinstance(raw, dict) or set(raw) not in (
                {"threshold", "ttl_seconds", "docs"},
                {"threshold", "ttl_seconds", "capacity", "docs"}) \
                or type(raw.get("capacity", 10000)) is not int \
                or not 1 <= raw.get("capacity", 10000) <= 10000 \
                or not isinstance(raw["threshold"], (int, float)) \
                or isinstance(raw["threshold"], bool) \
                or not 0 < raw["threshold"] <= 1 \
                or type(raw["ttl_seconds"]) is not int \
                or not 60 <= raw["ttl_seconds"] <= 365 * 86400 \
                or not isinstance(raw["docs"], list) \
                or len(raw["docs"]) > raw.get("capacity", 10000):
            raise ValueError("invalid cache snapshot")
        cache = cls(threshold=float(raw["threshold"]),
                    ttl_seconds=raw["ttl_seconds"],
                    capacity=raw.get("capacity", 10000))
        for doc in raw["docs"]:
            if not isinstance(doc, dict) or set(doc) not in (
                    {"id", "title", "body", "source", "learned_at"},
                    {"id", "title", "body", "source", "learned_at",
                     "alias", "demoted"}) \
                    or not all(isinstance(doc[k], str) for k in
                               ("id", "title", "body", "source")) \
                    or len(doc["title"]) > 500 \
                    or len(doc["body"]) > 20000 \
                    or len(doc["source"]) > 200 \
                    or type(doc["learned_at"]) is not int \
                    or not 0 <= doc["learned_at"] <= 2**40:
                raise ValueError("invalid cache doc")
            alias, demoted = doc.get("alias", {}), doc.get(
                "demoted", 0)
            if not isinstance(alias, dict) or len(alias) > 64 \
                    or any(not isinstance(k, str)
                           or not _TOKEN_RE.fullmatch(k)
                           or k in _STOP or not 2 <= len(k) <= 40
                           # Alias legitimo nasce de consulta
                           # sanitizada: hex longo nunca entra,
                           # nem via snapshot adulterado.
                           or (len(k) >= 32 and re.fullmatch(
                               r"[0-9a-f]+", k))
                           or type(v) is not int
                           or not 1 <= v <= 3
                           for k, v in alias.items()) \
                    or type(demoted) is not int \
                    or not 0 <= demoted <= 3:
                raise ValueError("invalid cache feedback state")
            # learn re-sanitiza: snapshot com PII/credencial/
            # termo privado nao volta (id nao confere ou recusa).
            doc_id = cache.learn(title=doc["title"], body=doc["body"],
                                 source=doc["source"],
                                 now=doc["learned_at"],
                                 sanitizer=sanitizer)
            cache._docs[doc_id]["alias"] = Counter(alias)
            cache._docs[doc_id]["demoted"] = demoted
            if doc_id != doc["id"] or len(cache._docs) != \
                    len({d["id"] for d in raw["docs"][:len(
                        cache._docs)]}):
                raise ValueError("cache doc id mismatch or duplicate")
        if len(cache._docs) != len(raw["docs"]):
            raise ValueError("duplicate cache doc")
        return cache


# -- bracos sob demanda -------------------------------------------------
class Arm:
    """Braco: ferramenta/MCP/busca. So ativa sob demanda do cerebro.

    ``kind``: "local" (ferramenta no aparelho), "online" (busca/
    fetch), "mcp" (servidor MCP explicitamente configurado pelo
    operador; o handler e quem fala com ele -- este modulo nao
    lanca processo nem baixa nada). Handler recebe a consulta JA
    sanitizada e devolve texto/HTML bruto nao confiavel.
    """

    def __init__(self, name: str, kind: str,
                 handler: Callable[[str], str]) -> None:
        if kind not in ("local", "online", "mcp"):
            raise ValueError("arm kind must be local|online|mcp")
        self.name, self.kind, self.handler = name, kind, handler
        self.activations = 0

    @property
    def needs_network(self) -> bool:
        return self.kind == "online"

    def run(self, sanitized_query: str) -> str:
        self.activations += 1
        return self.handler(sanitized_query)


class OfflineBrain:
    """Cerebro offline: local primeiro, braco so sob demanda.

    ``online=False`` = modo aviao inteligente: responde do
    cache/indice, enfileira o que nao sabe para quando houver rede,
    e continua trabalhando. ``model`` opcional e o modelo local
    (callable prompt->texto; provedores existentes); sem ele, a
    resposta e extrativa (trecho + fonte), sem fingir geracao.
    """

    def __init__(self, *, index: Any = None,
                 cache: SemanticCache | None = None,
                 arms: list[Arm] | None = None,
                 sanitizer: PrivacySanitizer | None = None,
                 model: Callable[[str], str] | None = None,
                 online: bool = False,
                 pending_capacity: int = 1000,
                 outbound_capacity: int = 10000) -> None:
        if type(pending_capacity) is not int \
                or not 1 <= pending_capacity <= 1000:
            raise ValueError(
                "pending_capacity must be an int in 1..1000")
        self.pending_capacity = pending_capacity
        if type(outbound_capacity) is not int \
                or not 1 <= outbound_capacity <= 10000:
            raise ValueError(
                "outbound_capacity must be an int in 1..10000")
        self.outbound_capacity = outbound_capacity
        self.outbound_dropped = 0
        self.index = index
        # cache vazio e falsy (__len__): `or` trocaria a capacidade
        self.cache = cache if cache is not None else SemanticCache()
        self.arms = list(arms or [])
        self.sanitizer = sanitizer or PrivacySanitizer()
        self.model, self.online = model, online
        self.pending: list[str] = []      # perguntas sem resposta
        self.outbound: list[str] = []     # consultas que sairam
        self._learned_seq = 0

    def _local_search(self, query: str, now: int) -> list[dict]:
        """Busca local agregada: cache semantico + indice local."""
        hits = [{**h, "origin": "cache"} for h in
                self.cache.search(query, now=now,
                                  sanitizer=self.sanitizer)]
        if self.index is not None:
            # Explicit AND: this hit/miss decides whether the brain
            # answers locally or goes outbound. The relaxed active
            # baseline (ContentIndex.search default) is candidate
            # generation for navigation; a partial-term match must
            # not suppress the outbound fetch, nor resurrect
            # cache-invalidated learned content via its index copy.
            for hit in self.index.search(query, limit=5,
                                         candidates="and"):
                entry = self.index.get(hit["source"], hit["id"])
                if not entry:
                    continue
                # Indice tambem e conteudo nao confiavel na
                # leitura: mesma re-sanitizacao do cache antes
                # de virar resposta/prompt do modelo.
                try:
                    title, body, source, flagged = \
                        _resanitize_fields(
                            entry["title"], entry["body"],
                            hit["source"], self.sanitizer)
                except ValueError:
                    continue
                if all(h["title"] != title for h in hits):
                    hits.append({"id": hit["id"], "title": title,
                                 "body": body, "source": source,
                                 "flagged_count": flagged,
                                 # open_id endereca o indice pelo
                                 # nome original da fonte, mesmo
                                 # se a exibicao foi redigida.
                                 "open_source": hit["source"],
                                 "score": hit["score"],
                                 "origin": "indice"})
        return hits

    def _answer(self, query: str, hits: list[dict], origin: str,
                **extra: Any) -> dict[str, Any]:
        top = hits[0]
        snippet = top["body"][:600]
        # Prompt do modelo so ve a consulta sanitizada (termo
        # privado/PII do usuario nao precisa entrar; credencial
        # nem redigida): hits ja vem re-sanitizados da busca.
        verdict = self.sanitizer.sanitize(query[:2000]) \
            if isinstance(query, str) else {"allowed": False}
        prompt_query = verdict["query"] if verdict["allowed"] \
            else "[consulta redigida]"
        text = snippet
        if self.model:
            try:
                raw = self.model(
                    f"Pergunta: {prompt_query}\nFonte local "
                    f"({top['source']}): {snippet}\n"
                    "Responda so com a fonte.")
            except Exception:
                # Modelo quebrado nao derruba o ask nem ecoa o
                # erro (pode conter consulta/credencial): cai p/
                # o snippet ja re-sanitizado, como braco quebrado.
                raw = None
            if isinstance(raw, str) and raw.strip():
                # Saida do modelo e texto nao confiavel na volta
                # ao host, igual a conteudo de pagina: mesma
                # re-sanitizacao da leitura (termo privado/PII
                # redigem, instrucao sai, credencial recusa a
                # resposta inteira e o snippet limpo assume).
                try:
                    _, clean, _, _ = _resanitize_fields(
                        "", raw[:20000], "", self.sanitizer)
                except ValueError:
                    clean = ""
                if clean.strip():
                    text = clean
        # Fontes enderecaveis pelo host: cache_id p/ feedback/
        # invalidate do cache aprendido, open_id p/ abrir no
        # indice local (id sozinho colide entre fontes).
        return {"status": "ok", "origin": origin, "answer": text,
                "sources": [{
                    "source": h["source"], "title": h["title"],
                    "origin": h.get("origin", origin),
                    "cache_id": h.get("id") if h.get(
                        "origin", origin) != "indice" else None,
                    "open_id": (f"{h.get('open_source', h['source'])}"
                                f"--{h['id']}"
                                if h.get("origin", origin) == "indice"
                                and h.get("id") else None),
                    "flagged_count": h.get("flagged_count", 0)}
                    for h in hits[:3]], **extra}

    def ask(self, query: str, *, now: int) -> dict[str, Any]:
        hits = self._local_search(query, now)
        if hits:
            return self._answer(query, hits, hits[0]["origin"],
                                outbound=False)
        # Braco local sob demanda antes de pensar em rede.
        for arm in self.arms:
            if arm.kind == "local":
                try:
                    raw = arm.run(query)  # local: consulta nao sai
                except Exception:
                    # Braco local quebrado nao derruba o cerebro:
                    # tenta o proximo / cai p/ fila ou braco online.
                    # Texto do erro nunca e ecoado (pode conter a
                    # consulta ou credencial do handler).
                    continue
                clean = extract_clean(raw)["text"]
                if clean:
                    try:
                        doc_id = self.cache.learn(
                            title=query[:120], body=clean,
                            source=f"braco-local:{arm.name}", now=now,
                            sanitizer=self.sanitizer)
                    except CacheCapacityError:
                        return {"status": "cache_cheio",
                                "origin": "local", "answer": None,
                                "outbound": False}
                    except ValueError:
                        return {"status": "bloqueado_privacidade",
                                "origin": "local", "answer": None,
                                "outbound": False}
                    # Resposta usa a forma sanitizada que persistiu,
                    # nunca o texto cru do braco/consulta.
                    stored = self.cache._docs[doc_id]
                    return self._answer(
                        query, self.cache.search(query, now=now,
                                          sanitizer=self.sanitizer)
                        or [{"id": doc_id, "title": stored["title"],
                             "body": stored["body"],
                             "source": stored["source"]}],
                        "braco_local", outbound=False)
        if not self.online:
            # Sanitiza ANTES de enfileirar: pending persiste em
            # snapshot, entao segredo nunca entra na fila.
            verdict = self.sanitizer.sanitize(query)
            if not verdict["allowed"]:
                return {"status": "bloqueado_privacidade",
                        "origin": "local", "answer": None,
                        "outbound": False,
                        "redactions": verdict["redactions"]}
            if verdict["query"] not in self.pending:
                if len(self.pending) >= self.pending_capacity:
                    return {"status": "fila_cheia", "origin": "local",
                            "answer": None, "outbound": False,
                            "pending": len(self.pending)}
                self.pending.append(verdict["query"])
            return {"status": "sem_cache_offline", "origin": "local",
                    "answer": None, "outbound": False,
                    "pending": len(self.pending)}
        # Online sob demanda: sanitizar ANTES de qualquer saida.
        verdict = self.sanitizer.sanitize(query)
        if not verdict["allowed"]:
            return {"status": "bloqueado_privacidade",
                    "origin": "local", "answer": None,
                    "outbound": False,
                    "redactions": verdict["redactions"]}
        arm = next((a for a in self.arms
                    if a.kind in ("online", "mcp")), None)
        if arm is None:
            return {"status": "sem_braco_online", "origin": "local",
                    "answer": None, "outbound": False}
        if len(self.outbound) >= self.outbound_capacity:
            self.outbound.pop(0)  # anel contado; resposta nao bloqueia
            self.outbound_dropped += 1
        self.outbound.append(verdict["query"])
        try:
            raw = arm.run(verdict["query"])
        except Exception:
            # Braco indisponivel (rede caiu, offline estrito
            # bloqueou no chokepoint, handler quebrou): enfileira
            # a consulta JA sanitizada p/ retry no flush, sem
            # ecoar o erro (pode conter consulta/credencial).
            if verdict["query"] not in self.pending and \
                    len(self.pending) < self.pending_capacity:
                self.pending.append(verdict["query"])
            return {"status": "braco_indisponivel",
                    "origin": arm.kind, "answer": None,
                    "outbound": True,
                    "pending": len(self.pending),
                    "redactions": verdict["redactions"]}
        extracted = extract_clean(raw)
        if not extracted["text"]:
            return {"status": "braco_sem_conteudo", "origin": arm.kind,
                    "answer": None, "outbound": True}
        # Aprende: cache + indice local, com proveniencia do braco.
        title = verdict["query"][:120]
        try:
            doc_id = self.cache.learn(
                title=title, body=extracted["text"],
                source=f"braco-{arm.kind}:{arm.name}", now=now,
                sanitizer=self.sanitizer)
        except CacheCapacityError:
            # Pendente (se havia) fica retida p/ retry; nao finge ok.
            return {"status": "cache_cheio", "origin": arm.kind,
                    "answer": None, "outbound": True}
        except ValueError:
            return {"status": "bloqueado_privacidade",
                    "origin": arm.kind, "answer": None,
                    "outbound": True}
        # Indice recebe a forma sanitizada que persistiu no
        # cache, nunca o texto cru do braco.
        stored = self.cache._docs[doc_id]
        if self.index is not None:
            self._learned_seq += 1
            try:
                self.index.register(
                    "aprendido", f"doc-{self._learned_seq}",
                    title=stored["title"], body=stored["body"],
                    links=[])
            except ValueError:
                pass
        for queued in (query, verdict["query"]):
            if queued in self.pending:
                self.pending.remove(queued)
        hits = self.cache.search(verdict["query"], now=now,
                                 sanitizer=self.sanitizer) or [
            {"id": doc_id, "title": stored["title"],
             "body": stored["body"], "source": stored["source"]}]
        return self._answer(query, hits, f"braco_{arm.kind}",
                            outbound=True,
                            redactions=verdict["redactions"],
                            flagged_instructions=extracted[
                                "flagged_instructions"])

    def search_cache(self, query: str, *, now: int,
                     limit: int = 5) -> dict[str, Any]:
        """Busca offline pura na biblioteca aprendida.

        Diferente do ask: nunca usa braco (local ou online),
        nunca enfileira, nunca audita outbound -- host consulta
        o que o Aurix ja sabe sem disparar egress nem fila. A
        consulta e sanitizada ANTES de casar (mesmo sanitizer
        do ask): bloqueada (credencial/sem conteudo publico)
        volta hits=[] sem tocar cache/stats -- sem oraculo de
        existencia p/ segredo; redigida casa so pela forma
        sanitizada. Hits re-sanitizados na leitura (regra do
        open_cache) e sem corpo: cache_id/title/source/score/
        flagged_count, leitura enderecada continua open_cache.
        Stats de reuso do cache contam a consulta permitida
        (hit/miss), igual ao caminho local do ask.
        """
        if not isinstance(query, str) or len(query) > 2000 \
                or type(now) is not int \
                or not 0 <= now <= 2**40 \
                or type(limit) is not int \
                or not 1 <= limit <= 20:
            raise ValueError(
                "query text <=2000, now int 0..2**40, "
                "limit int 1..20")
        verdict = self.sanitizer.sanitize(query)
        if not verdict["allowed"]:
            return {"hits": [], "blocked": True,
                    "redactions": verdict["redactions"],
                    "reason": verdict["reason"]}
        hits = self.cache.search(verdict["query"], now=now,
                                 limit=limit,
                                 sanitizer=self.sanitizer)
        return {"hits": [{"cache_id": h["id"],
                          "title": h["title"],
                          "source": h["source"],
                          "score": h["score"],
                          "flagged_count": h["flagged_count"]}
                         for h in hits],
                "blocked": False,
                "redactions": verdict["redactions"],
                "reason": "ok"}

    def expire_sweep(self, *, now: int) -> int:
        """Poda cache vencido; pending (sem timestamp, fila do
        usuario) nao expira aqui. Retorna docs podados."""
        return self.cache.expire_sweep(now=now)

    def flush_pending(self, *, now: int) -> list[dict[str, Any]]:
        """Quando a rede volta: resolve a fila (sincronizacao
        controlada, uma a uma, mesma sanitizacao)."""
        results = []
        for query in list(self.pending):
            results.append(self.ask(query, now=now))
        return results

    # -- restart: cache + pending sanitizado, volta offline -----------
    def snapshot_state(self) -> dict[str, Any]:
        """Cache aprendido + fila pending (ja sanitizada) p/ restart.

        Sem historico de saidas, sem flag online: restore sempre
        comeca offline e o host decide religar os bracos. Checksum
        sem chave != autenticacao; restore revalida tudo (ids do
        cache, pending == forma sanitizada, sem credencial).
        Exportacao re-sanitiza com o sanitizer ATUAL do operador
        (cache via export_state; pending idem): termo que virou
        privado depois nao persiste no snapshot, entrada pending
        bloqueada (credencial/sem conteudo) e' descartada sem eco
        e duplicata pos-redacao funde -- snapshot nunca e' o
        caminho p/ guardar o que a leitura ja nao mostra.
        """
        pending: list[str] = []
        for query in self.pending:
            try:
                verdict = self.sanitizer.sanitize(query)
            except (TypeError, ValueError):
                continue
            if verdict["allowed"] \
                    and verdict["query"] not in pending:
                pending.append(verdict["query"])
        state = {"version": 1, "kind": "aurix-offline-brain",
                 "cache": self.cache.export_state(
                     sanitizer=self.sanitizer),
                 "pending": pending,
                 "pending_capacity": self.pending_capacity,
                 "outbound_capacity": self.outbound_capacity,
                 "learned_seq": self._learned_seq}
        state["checksum"] = hashlib.sha256(json.dumps(
            state, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode()).hexdigest()
        return state

    @classmethod
    def restore_state(cls, state: Any, *, index: Any = None,
                      arms: list[Arm] | None = None,
                      sanitizer: PrivacySanitizer | None = None,
                      model: Callable[[str], str] | None = None
                      ) -> "OfflineBrain":
        if not isinstance(state, dict) or set(state) not in (
                {"version", "kind", "cache", "pending", "learned_seq",
                 "checksum"},
                {"version", "kind", "cache", "pending",
                 "pending_capacity", "learned_seq", "checksum"},
                {"version", "kind", "cache", "pending",
                 "pending_capacity", "outbound_capacity",
                 "learned_seq", "checksum"}) \
                or state["version"] != 1 \
                or state["kind"] != "aurix-offline-brain" \
                or type(state.get("pending_capacity", 1000)) is not int \
                or not 1 <= state.get("pending_capacity", 1000) <= 1000 \
                or type(state.get("outbound_capacity", 10000)) is not int \
                or not 1 <= state.get("outbound_capacity", 10000) <= 10000 \
                or not isinstance(state["pending"], list) \
                or len(state["pending"]) > state.get(
                    "pending_capacity", 1000) \
                or type(state["learned_seq"]) is not int \
                or not 0 <= state["learned_seq"] <= 10**9 \
                or not isinstance(state["checksum"], str) \
                or not hmac.compare_digest(state["checksum"],
                    hashlib.sha256(json.dumps(
                        {k: v for k, v in state.items()
                         if k != "checksum"}, sort_keys=True,
                        ensure_ascii=False,
                        separators=(",", ":")).encode()).hexdigest()):
            raise ValueError("invalid or tampered brain snapshot")
        brain = cls(index=index,
                    cache=SemanticCache.import_state(
                        state["cache"], sanitizer=sanitizer),
                    arms=arms, sanitizer=sanitizer, model=model,
                    online=False,
                    pending_capacity=state.get("pending_capacity", 1000),
                    outbound_capacity=state.get(
                        "outbound_capacity", 10000))
        seen: set[str] = set()
        for query in state["pending"]:
            if not isinstance(query, str) or query in seen:
                raise ValueError("invalid pending queue")
            verdict = brain.sanitizer.sanitize(query)
            if not verdict["allowed"] or verdict["query"] != query:
                raise ValueError("pending not in sanitized form")
            seen.add(query)
        brain.pending = list(state["pending"])
        brain._learned_seq = state["learned_seq"]
        return brain
