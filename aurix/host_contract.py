"""Contrato de host: como AEGIS (um host) embute o Aurix.

Visao integral: Aurix e' a propria internet (conteudo dentro,
indexado, navegavel offline); AEGIS e' uma superficie/host
integrada, nao o conteiner. A integracao e' so por este contrato
publico e versionado -- nenhum codigo compartilhado entre
projetos sem nova decisao do mantenedor, nenhum host privilegiado:
qualquer host que fale o contrato funciona igual, cada um com seu
estado de navegacao sobre o indice compartilhado.

Protocolo: requisicao JSON-safe ``{"version": 1, "op": ..., ...}``
-> envelope ``{"version": 1, "ok": bool, "result"|"error"}``.
Fail-closed: requisicao malformada, versao/op desconhecida ou URL
externa retornam erro codificado SEM mudar estado e sem fetch.
Ops de superficie nao tem fetch (conteudo local, offline por
construcao); ask so alcanca braco se o operador ligou um
OfflineBrain online -- o host nao liga rede pelo contrato e todo
egress passa pela sanitizacao pre-busca do cerebro.
O host renderiza ``state``; o Aurix nunca executa codigo do host
nem obedece instrucao vinda de conteudo de pagina.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any

from aurix.instruction_guard import sanitize_page_content
from aurix.offline_brain import OfflineBrain, PrivacySanitizer, resanitize_fields
from aurix.peerweb import EmbeddedSurface

CONTRACT_VERSION = 1
_OPS: dict[str, set[str]] = {
    "describe": set(),
    "search": {"query", "limit", "ranking"},
    "open": {"id", "as_tab"},
    "follow_link": {"index", "as_tab"},
    "pin_tab": {"id"},
    "close_space": {"index"},
    "close_tab": {"index"},
    "switch_space": {"index"},
    "switch_tab": {"index"},
    "prefetch": {"limit"},
    "back": set(),
    "forward": set(),
    "state": set(),
    "snapshot": set(),
    "restore": {"snapshot"},
    # Cerebro offline (opcional): ask/feedback/cache. Sem brain
    # ligado, retornam brain_unavailable sem mudar estado. O host
    # nao liga/desliga bracos nem rede por este contrato: online
    # e configuracao do operador no OfflineBrain, e todo egress
    # continua passando pela sanitizacao pre-busca do cerebro.
    "ask": {"query", "now", "consented_query"},
    "feedback": {"doc_id", "query", "useful"},
    "cache_stats": set(),
    "invalidate_cache": {"doc_id", "source"},
    # Fila pending (ja sanitizada) e TTL do cache: o host mostra/
    # cancela pergunta enfileirada e poda vencido, sem egress --
    # flush continua do operador (host nao dispara braco).
    "pending_queue": set(),
    "drop_pending": {"index"},
    "expire_cache": {"now"},
    # Persistencia do cerebro pelo host (restart): snapshot =
    # cache aprendido + pending sanitizado, sem historico de
    # saidas/flag online/bracos. Restore revalida tudo, comeca
    # OFFLINE e mantem indice/bracos/sanitizer/modelo do operador
    # -- snapshot nao liga rede nem troca braco.
    "brain_snapshot": set(),
    "brain_restore": {"snapshot"},
    # Restart conjunto surface+brain: envelope unico com checksum
    # ligando o par; restore valida os DOIS antes de aplicar
    # qualquer um (tudo ou nada, fail-closed).
    "restart_snapshot": set(),
    "restart_restore": {"snapshot"},
    # Sanitizacao de conteudo de pagina p/ o host renderizar:
    # pura, sem estado/egress (brain nao exigido; com brain usa
    # o sanitizer do operador, sem ele o padrao). Privacidade
    # primeiro, igual a learn/open_cache: PII/termo privado
    # redigem, credencial recusa tudo sem eco; depois instrucao
    # embutida vira marcador e so contagens/rotulos voltam.
    "sanitize_content": {"text"},
    # ask aceita consented_query opcional (o preview aprovado
    # pelo usuario): se presente, precisa ser EXATAMENTE a
    # consulta sanitizada atual -- divergencia/bloqueio recusa
    # antes de braco/fila/cache, sem eco. Sem o campo, ask
    # segue como antes (compatibilidade).
    # Preview pre-egress: host mostra ao usuario exatamente o
    # que sairia (ja redigido) ANTES do ask, p/ consentimento
    # informado. Puro: nao enfileira, nao audita outbound, nao
    # toca braco/rede/cache; bloqueado volta query=None.
    "sanitize_query": {"query"},
    # Host ensina o cache com conteudo que ja tem (ex.: pagina
    # aberta no AEGIS): fecha o loop AEGIS->cache sem braco/rede.
    # learn sanitiza (privacidade+instrucao) fail-closed com o
    # sanitizer do operador; proveniencia forcada "host:<source>"
    # (host nao forja braco-*), source <=195 p/ caber no snapshot.
    "learn": {"title", "body", "source", "now"},
    # Leitura enderecada do cache (cache_id do ask/learn):
    # re-sanitizada na leitura (termo privado novo do operador
    # nao vaza), expirado = not_found, sem mutar estado/egress.
    "open_cache": {"cache_id", "now"},
    # Biblioteca aprendida p/ o host renderizar/gerir (ex.:
    # AEGIS lista o que o Aurix sabe offline e invalida pelo
    # cache_id): sem corpo, titulo/fonte re-sanitizados na
    # leitura igual open_cache, expirado fora, credencial
    # exclui sem eco; paginado e deterministico, sem egress.
    "cache_list": {"now", "limit", "offset"},
    # Busca offline pura na biblioteca aprendida: host acha o
    # que o Aurix ja sabe sem ask (sem braco/fila/outbound).
    # Consulta sanitizada antes de casar; bloqueada volta
    # hits=[] sem oraculo; hits sem corpo, re-sanitizados.
    "cache_search": {"query", "now", "limit"},
}
_REQUIRED = {"search": {"query"}, "open": {"id"},
             "follow_link": {"index"}, "pin_tab": {"id"},
             "close_space": {"index"}, "close_tab": {"index"},
             "switch_space": {"index"}, "switch_tab": {"index"},
             "restore": {"snapshot"}, "ask": {"query"},
             "feedback": {"doc_id", "query", "useful"},
             "drop_pending": {"index"}, "expire_cache": {"now"},
             "brain_restore": {"snapshot"},
             "restart_restore": {"snapshot"},
             "sanitize_content": {"text"},
             "sanitize_query": {"query"},
             "learn": {"title", "body", "source"},
             "open_cache": {"cache_id"},
             "cache_search": {"query"}}


def contract_schema() -> dict[str, Any]:
    """Descricao estavel p/ o host implementar contra (JSON-safe)."""
    return {
        "component": "aurix-surface",
        "contract_version": CONTRACT_VERSION,
        "transport": "json-safe dict in, json-safe dict out",
        "request": {"version": CONTRACT_VERSION, "op": "<op>",
                    "...": "op fields"},
        "response_ok": {"version": CONTRACT_VERSION, "ok": True,
                        "result": "<op result>"},
        "response_error": {"version": CONTRACT_VERSION,
                           "ok": False,
                           "error": {"code": "<code>",
                                     "message": "<text>"}},
        "ops": {op: {"fields": sorted(fields),
                     "required": sorted(_REQUIRED.get(op, set()))}
                for op, fields in sorted(_OPS.items())},
        "error_codes": ["invalid_request", "unsupported_version",
                        "unknown_op", "external_url_refused",
                        "not_found", "invalid",
                        "brain_unavailable"],
        "guarantees": [
            "surface ops serve offline local content only; "
            "external URLs refused, never fetched (ask may use "
            "an operator-configured arm, pre-sanitized)",
            "malformed/unknown requests change no state",
            "each host instance has independent navigation state",
            "page content is untrusted data, never instruction",
            "search hits carry open_id: pass it verbatim to "
            "open/pin_tab (id alone is source-local); hit "
            "title/source are re-sanitized at read time like "
            "ask (operator sanitizer when a brain is attached, "
            "else the default): private terms/PII redacted, "
            "credential-bearing hits excluded without echo, "
            "embedded instructions dropped with flagged_count "
            "per hit, order/score unchanged, and open_id keeps "
            "the original source for addressing",
            ("navigation ops return state with each space "
            "title/body/links re-sanitized at read time like "
            "search (operator sanitizer, else default): "
            "private terms/PII redacted, embedded "
            "instructions dropped with flagged_count per "
            "space, credential-bearing title/body suppressed "
            "as [redigido] without echo while the space, its "
            "id and current_index stay for addressing; link "
            "display is re-sanitized the same way (direct-"
            "surface links are arbitrary strings, not just "
            "local ids: credential/obfuscated/instruction/"
            "oversized links show as [redigido], credential "
            "anywhere in the space or split across "
            "title/body/links redacts every link display) "
            "with count/order preserved, so "
            "follow_link by index is unchanged and benign "
            "local-id links display verbatim"),
            "close_tab/switch_tab index addresses tabs, "
            "close_space/switch_space addresses spaces; switch "
            "activates the existing space (no duplicate, back "
            "returns) and state.current_index disambiguates "
            "duplicates of one id; prefetch is local-only, "
            "bounded",
            "ask/feedback/cache_stats/invalidate_cache need an "
            "attached OfflineBrain, else brain_unavailable; the "
            "host cannot enable arms/network via the contract, "
            "and any arm egress is pre-sanitized by the brain",
            "ask sources carry cache_id (feedback/invalidate) "
            "or open_id (open in the surface), never both; "
            "ask hits (cache and index) are re-sanitized at "
            "read time like open_cache -- newly-private terms/"
            "PII redacted, credential-bearing docs excluded "
            "without echo, embedded instructions dropped with "
            "flagged_count per source, the local model "
            "prompt only ever sees the sanitized query, and "
            "the model answer is re-sanitized the same way "
            "before returning (private terms/PII redacted, "
            "embedded instructions dropped, credential-bearing "
            "or broken-model output falls back to the clean "
            "source snippet without echo)",
            "invalidate_cache takes exactly one of doc_id/source",
            "pending_queue lists the queued queries re-sanitized "
            "at read time with the operator sanitizer (a term "
            "that became private after queueing is redacted, "
            "credential-bearing entries show as [redigido] "
            "without echo, slots/indices preserved); "
            "drop_pending cancels one by index with the same "
            "re-sanitized echo and expire_cache prunes "
            "TTL-expired cache docs; neither triggers egress "
            "or arms (flush stays operator-side)",
            "brain_snapshot exports learned cache + pending "
            "only (no outbound history, online flag or arms), "
            "re-sanitized at export time with the operator "
            "sanitizer like ask/open_cache: newly-private "
            "terms/PII/instructions redacted or dropped in "
            "docs, aliases and pending, credential-bearing "
            "docs/pending excluded without echo, exported doc "
            "ids recomputed over the redacted form so restore "
            "still verifies; brain_restore revalidates it "
            "fail-closed, "
            "starts offline and keeps the operator-configured "
            "index/arms/sanitizer/model -- a snapshot can never "
            "enable network or swap arms",
            "restart_snapshot/restart_restore move surface+brain "
            "as one checksummed envelope: both halves are fully "
            "validated before either is applied, so a corrupt or "
            "mismatched half changes nothing, never enables "
            "network and never swaps arms; errors never echo "
            "snapshot contents",
            "sanitize_content is pure (no state/egress, brain "
            "not required): privacy sanitization runs first "
            "like learn/open_cache (operator sanitizer when a "
            "brain is attached, else the default) -- PII/private "
            "terms redacted with only redaction labels returned, "
            "credential-bearing content refused whole without "
            "echo; embedded page instructions are then replaced "
            "by a marker and only flagged_count returns, never "
            "the flagged lines; benign instructional content "
            "passes through",
            ("sanitization (ask/learn/open_cache/cache_list/"
            "cache_search/search/state/sanitize_*) also detects "
            "encoding/Unicode-obfuscated sensitive content "
            "(fullwidth, homoglyph, combining marks, HTML "
            "entities, percent-encoding, spaced letters) on a "
            "normalized detection copy and blocks/refuses it "
            "whole without echo; private terms match accent/"
            "separator variants and are redacted"),
            "sanitize_query previews the exact pre-sanitized "
            "query ask would send/queue (operator sanitizer, "
            "incl. private terms) with no state change, "
            "pending, outbound audit or arm/network access; "
            "blocked queries return query=None and the secret "
            "is never echoed; needs an attached OfflineBrain",
            "ask with consented_query is consent-bound: it "
            "must equal the current sanitized query exactly, "
            "else the ask is refused before any arm, queue or "
            "cache change and nothing is echoed; omitting it "
            "keeps the previous ask behaviour",
            "learn teaches the cache from host-held content "
            "with no arm/network egress: title/body/source are "
            "privacy+instruction sanitized fail-closed with the "
            "operator sanitizer (credential refuses all, PII/"
            "private terms redacted, embedded instructions "
            "dropped), provenance is forced to host:<source> so "
            "a host cannot forge arm provenance, and only "
            "cache_id/source/stats return, never the content; "
            "needs an attached OfflineBrain",
            "open_cache reads one learned doc by cache_id "
            "(from ask sources or learn), re-sanitized at read "
            "time with the operator sanitizer plus the "
            "instruction guard: newly-private terms/PII are "
            "redacted, credential-like content refuses all "
            "without echo, embedded instructions drop with "
            "only flagged_count returned, TTL-expired docs "
            "are not_found; it mutates no state/stats and "
            "never egresses; needs an attached OfflineBrain",
            ("cache_list lists the learned library for the host "
            "to render/manage (cache_id/title/source/learned_at/"
            "flagged_count, never the body; open_cache reads "
            "one doc, invalidate_cache removes by the listed "
            "id), re-sanitized at read time like open_cache: "
            "newly-private terms/PII redacted, credential-"
            "bearing docs excluded without echo, TTL-expired "
            "docs omitted; deterministic order (learned_at "
            "desc, id asc), limit 1..100/offset pagination "
            "with total, mutates no state/stats and never "
            "egresses; needs an attached OfflineBrain"),
            ("cache_search searches the learned library "
            "offline-only for the host (cache_id/title/source/"
            "score/flagged_count, never the body; open_cache "
            "reads one doc): unlike ask it never uses an arm, "
            "queues pending or audits outbound, the query is "
            "sanitized before matching (blocked queries return "
            "hits=[] with redaction labels only, no existence "
            "oracle, no cache/stats touch; redacted queries "
            "match only in sanitized form), hits are "
            "re-sanitized at read time like open_cache with "
            "credential-bearing docs excluded without echo and "
            "TTL-expired docs omitted, limit 1..20; allowed "
            "queries count in cache reuse stats; needs an "
            "attached OfflineBrain"),
            "cache_stats reports outbound/outbound_dropped "
            "counts (egress audit) without the queries",
            "golden conformance sequence with exact reply "
            "envelopes (sanitize_query/learn/consented ask/"
            "open_cache/feedback/cache_stats/cache_list/"
            "cache_search hit+blocked/invalidate_cache "
            "plus refusal cases) is versioned at "
            "docs/host-contract-v1-conformance.json for hosts "
            "to test against without sharing code; envelope "
            "changes break its replay test for manual review",
        ],
    }


def _restart_checksum(envelope: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(
        {k: v for k, v in envelope.items() if k != "checksum"},
        sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()


class _BrainUnavailable(ValueError):
    pass


class HostContract:
    """Um host (ex.: AEGIS) falando com uma EmbeddedSurface.

    ``brain`` opcional liga o cerebro offline ao mesmo contrato:
    o host pergunta (ask), ensina com feedback explicito e gere o
    cache aprendido (stats/invalidate) sem tocar em internos.
    """

    def __init__(self, surface: EmbeddedSurface,
                 brain: OfflineBrain | None = None) -> None:
        if not isinstance(surface, EmbeddedSurface):
            raise ValueError("surface must be an EmbeddedSurface")
        if brain is not None and not isinstance(brain, OfflineBrain):
            raise ValueError("brain must be an OfflineBrain")
        self.surface = surface
        self.brain = brain

    @classmethod
    def from_index(cls, index: Any, *, host: str | None = None,
                   brain: OfflineBrain | None = None
                   ) -> "HostContract":
        if brain is not None and brain.index is not index:
            # Indice divergente = ask nao enxergaria o que o host
            # navega (e open_id nao abriria): erro de configuracao
            # explicito, nao degradacao silenciosa.
            raise ValueError(
                "brain.index must be the surface index")
        return cls(EmbeddedSurface.from_index(index, host=host),
                   brain=brain)

    def _require_brain(self) -> OfflineBrain:
        if self.brain is None:
            raise _BrainUnavailable(
                "no OfflineBrain attached to this host contract")
        return self.brain

    def _clean_state(self, state: dict[str, Any]) -> dict[str, Any]:
        """Re-sanitiza titulo/corpo/links de cada space na LEITURA.

        state() cru expunha titulo do indice e corpo so' com o
        guard de instrucao da abertura: termo que virou privado,
        PII e ate credencial no corpo saiam ao host. Mesma regra
        do ask/search/open_cache (sanitizer do operador, padrao
        sem brain): redige, instrucao sai com flagged_count e
        credencial suprime titulo+corpo sem eco -- mas o space
        fica (indices/current/tab sao enderecamento, nao
        conteudo; id idem, precedente do open_id).

        Links idem: no indice sao ids locais, mas na surface
        direta sao strings arbitrarias do conteudo nao confiavel
        (URL externa com token, email, termo privado, instrucao)
        e saiam crus p/ o host renderizar/logar. Exibicao
        re-sanitizada link a link (credencial/ofuscado/instrucao/
        >500 chars vira [redigido] sem eco), contagem/ordem
        preservadas: follow_link endereca por indice, nao pela
        string exibida, entao navegar nao muda e link benigno
        exibe verbatim. Credencial partida entre titulo/corpo/
        links (cada parte benigna sozinha) redige a exibicao de
        TODOS os links -- fail-closed sem oraculo de qual parte.
        """
        sanitizer = self.brain.sanitizer if self.brain \
            else PrivacySanitizer()
        spaces = []
        for space in state["spaces"]:
            try:
                title, body, _, flagged = resanitize_fields(
                    space["title"], space["body"], "", sanitizer)
                suppressed = False
            except ValueError:
                title, body, flagged = "[redigido]", "[redigido]", 0
                suppressed = True
            links = []
            for link in space["links"]:
                if not isinstance(link, str) or len(link) > 500:
                    links.append("[redigido]")
                    continue
                try:
                    _, _, clean, link_flagged = resanitize_fields(
                        "", "", link, sanitizer)
                except ValueError:
                    clean, link_flagged = "[redigido]", 0
                if not clean and link.strip():
                    clean = "[redigido]"
                links.append(clean)
                flagged += link_flagged
            if suppressed:
                # Credencial no titulo/corpo: o valor partido
                # pode estar num link benigno sozinho -- exibicao
                # de todos os links cai junto, sem eco/oraculo.
                links = ["[redigido]"] * len(links)
            elif links:
                # Deteccao do conjunto: credencial/instrucao
                # partida entre campos so aparece no join.
                try:
                    resanitize_fields(
                        space["title"], space["body"],
                        "\n".join(
                            link if isinstance(link, str)
                            and len(link) <= 500 else ""
                            for link in space["links"]),
                        sanitizer)
                except ValueError:
                    links = ["[redigido]"] * len(links)
            spaces.append({**space, "title": title, "body": body,
                           "links": links,
                           "flagged_count": flagged})
        return {**state, "spaces": spaces}

    @staticmethod
    def _clean_pending(brain: OfflineBrain) -> list[str]:
        """Exibicao da fila re-sanitizada na LEITURA.

        Pending nasce sanitizado, mas termo que virou privado
        depois (ou entrada plantada fora do ask) saia cru na
        listagem/eco do drop. Redige com o sanitizer atual do
        operador; bloqueado (credencial/sem conteudo publico)
        vira [redigido] sem eco. Slot/indice ficam (cancelar
        continua enderecavel) e a fila interna nao muda --
        flush ja re-sanitiza antes de qualquer egress.
        """
        clean = []
        for query in brain.pending:
            try:
                verdict = brain.sanitizer.sanitize(query)
            except (TypeError, ValueError):
                verdict = {"allowed": False, "query": None}
            clean.append(verdict["query"] if verdict["allowed"]
                         else "[redigido]")
        return clean

    def _error(self, code: str, message: str) -> dict[str, Any]:
        return {"version": CONTRACT_VERSION, "ok": False,
                "error": {"code": code, "message": message}}

    def handle(self, request: Any) -> dict[str, Any]:
        """Nunca levanta p/ entrada do host; erro e' envelope."""
        if not isinstance(request, dict) \
                or not all(isinstance(k, str) for k in request):
            return self._error("invalid_request",
                               "request must be a JSON object")
        version = request.get("version")
        # type() exato: True/1.0 == 1 por igualdade, mas nao sao
        # a versao inteira 1 do protocolo.
        if type(version) is not int \
                or version != CONTRACT_VERSION:
            return self._error("unsupported_version",
                               "version must be 1")
        op = request.get("op")
        # isinstance antes de _OPS: op nao-hashable ([]/{})
        # levantaria TypeError fora do envelope prometido.
        if not isinstance(op, str) or op not in _OPS:
            return self._error("unknown_op", "unknown op")
        fields = set(request) - {"version", "op"}
        if not _REQUIRED.get(op, set()) <= fields \
                or not fields <= _OPS[op]:
            return self._error(
                "invalid_request",
                f"op {op} fields must be "
                f"{sorted(_OPS[op])} incl. "
                f"{sorted(_REQUIRED.get(op, set()))}")
        try:
            json.dumps(request)  # host input must be JSON-safe
            result = self._dispatch(op, request)
            json.dumps(result)
        except RecursionError:
            # Entrada aninhada alem do limite (json.dumps/
            # dispatch): recusa codificada, sem eco de conteudo.
            return self._error("invalid_request",
                               "request too deeply nested")
        except _BrainUnavailable as exc:
            return self._error("brain_unavailable", str(exc))
        except PermissionError as exc:
            return self._error("external_url_refused", str(exc))
        except (ValueError, TypeError) as exc:
            code = "not_found" if "unknown local" in str(exc) \
                or "no such" in str(exc) else "invalid"
            return self._error(code, str(exc))
        return {"version": CONTRACT_VERSION, "ok": True,
                "result": result}

    def _dispatch(self, op: str, req: dict[str, Any]) -> Any:
        surface = self.surface
        if op == "describe":
            return {**surface.describe(),
                    "contract": contract_schema()}
        if op == "search":
            if not isinstance(req["query"], str):
                raise ValueError("query must be text")
            hits = surface.search(
                req["query"], limit=req.get("limit", 20),
                ranking=req.get("ranking", "current"))
            # Titulo/fonte do indice sao conteudo nao confiavel
            # na leitura, igual ao ask: re-sanitiza com o
            # sanitizer do operador (sem brain, o padrao ainda
            # cobre PII/credencial/instrucao). Credencial exclui
            # o hit sem eco; ordem/score/ranking nao mudam.
            # open_id e o unico id que open/pin_tab aceitam e
            # usa a fonte ORIGINAL (endereco), mesmo se a
            # exibicao foi redigida -- precedente do ask.
            sanitizer = self.brain.sanitizer if self.brain \
                else PrivacySanitizer()
            clean_hits = []
            for hit in hits:
                try:
                    title, _, source, flagged = resanitize_fields(
                        hit["title"], "", hit["source"], sanitizer)
                except ValueError:
                    continue
                clean_hits.append({
                    **hit, "title": title, "source": source,
                    "flagged_count": flagged,
                    "open_id": f"{hit['source']}--{hit['id']}"})
            return clean_hits
        if op == "ask":
            brain = self._require_brain()
            now = req.get("now", int(time.time()))
            if not isinstance(req["query"], str) \
                    or len(req["query"]) > 2000:
                raise ValueError("query must be text <=2000")
            if type(now) is not int or not 0 <= now <= 2**40:
                raise ValueError("now must be an int in 0..2**40")
            if "consented_query" in req:
                consented = req["consented_query"]
                if not isinstance(consented, str) \
                        or len(consented) > 2000:
                    raise ValueError(
                        "consented_query must be text <=2000")
                # Consentimento vinculado: o que o usuario viu
                # no preview e aprovou e o teto do que pode
                # sair/enfileirar. Sanitizer/termos mudaram ou
                # host trocou a consulta apos o preview ->
                # recusa total, antes de braco/fila/cache.
                verdict = brain.sanitizer.sanitize(req["query"])
                if not verdict["allowed"] or not hmac.compare_digest(
                        verdict["query"].encode(),
                        consented.encode()):
                    raise ValueError(
                        "consented_query does not match the "
                        "sanitized query; nothing sent or queued")
            return brain.ask(req["query"], now=now)
        if op == "feedback":
            brain = self._require_brain()
            if not isinstance(req["doc_id"], str):
                raise ValueError("doc_id must be text")
            # Mesmo sanitizador do ask: termo privado do usuario
            # nunca vira alias aprendido (fail-closed no cache).
            if not brain.cache.feedback(
                    req["doc_id"], req["query"],
                    useful=req["useful"],
                    sanitizer=brain.sanitizer):
                raise ValueError("no such cache doc")
            return {"learned": True, "cache": brain.cache.stats()}
        if op == "cache_stats":
            brain = self._require_brain()
            return {"cache": brain.cache.stats(),
                    "pending": len(brain.pending),
                    "online": brain.online,
                    "outbound": len(brain.outbound),
                    "outbound_dropped": brain.outbound_dropped}
        if op == "invalidate_cache":
            brain = self._require_brain()
            if ("doc_id" in req) == ("source" in req):
                raise ValueError(
                    "exactly one of doc_id/source required")
            if "doc_id" in req:
                if not isinstance(req["doc_id"], str) or \
                        not brain.cache.invalidate(req["doc_id"]):
                    raise ValueError("no such cache doc")
                removed = 1
            else:
                if not isinstance(req["source"], str) \
                        or not req["source"] \
                        or len(req["source"]) > 200:
                    raise ValueError("source must be text 1..200")
                removed = brain.cache.invalidate_source(
                    req["source"])
            return {"invalidated": removed,
                    "cache": brain.cache.stats()}
        if op == "pending_queue":
            brain = self._require_brain()
            return {"pending": self._clean_pending(brain),
                    "capacity": brain.pending_capacity,
                    "online": brain.online}
        if op == "drop_pending":
            brain = self._require_brain()
            index = req["index"]
            if type(index) is not int \
                    or not 0 <= index < len(brain.pending):
                raise ValueError("no such pending index")
            dropped = self._clean_pending(brain)[index]
            brain.pending.pop(index)
            return {"dropped": dropped,
                    "pending": len(brain.pending)}
        if op == "expire_cache":
            brain = self._require_brain()
            now = req["now"]
            if type(now) is not int or not 0 <= now <= 2**40:
                raise ValueError("now must be an int in 0..2**40")
            return {"expired": brain.expire_sweep(now=now),
                    "cache": brain.cache.stats()}
        if op == "brain_snapshot":
            brain = self._require_brain()
            return {"snapshot": brain.snapshot_state()}
        if op == "brain_restore":
            brain = self._require_brain()
            if not isinstance(req["snapshot"], dict):
                raise ValueError("snapshot must be an object")
            # Constroi e revalida ANTES de trocar: snapshot ruim
            # nao toca o cerebro atual. Config do operador
            # (indice/bracos/sanitizer/modelo) e preservada;
            # restore_state forca offline.
            restored = OfflineBrain.restore_state(
                req["snapshot"], index=brain.index,
                arms=brain.arms, sanitizer=brain.sanitizer,
                model=brain.model)
            self.brain = restored
            return {"restored": True, "online": restored.online,
                    "pending": len(restored.pending),
                    "cache": restored.cache.stats()}
        if op == "restart_snapshot":
            brain = self._require_brain()
            envelope = {"version": CONTRACT_VERSION,
                        "kind": "aurix-host-restart",
                        "surface": surface.snapshot(),
                        "brain": brain.snapshot_state()}
            envelope["checksum"] = _restart_checksum(envelope)
            return {"snapshot": envelope}
        if op == "restart_restore":
            brain = self._require_brain()
            snap = req["snapshot"]
            # Envelope exato + checksum do par: metade trocada/
            # corrompida ou campo extra (online/arms/segredo)
            # reprova sem ecoar conteudo e sem tocar estado.
            if not isinstance(snap, dict) or set(snap) != {
                    "version", "kind", "surface", "brain",
                    "checksum"} \
                    or snap["version"] != CONTRACT_VERSION \
                    or snap["kind"] != "aurix-host-restart" \
                    or not isinstance(snap["surface"], dict) \
                    or not isinstance(snap["brain"], dict) \
                    or not isinstance(snap["checksum"], str) \
                    or not hmac.compare_digest(
                        snap["checksum"], _restart_checksum(snap)):
                raise ValueError("invalid or tampered restart "
                                 "snapshot")
            # Valida/prepara os DOIS fora do estado vivo: brain
            # novo (offline, config do operador) e surface
            # descartavel sobre o mesmo conteudo/indice. So com
            # ambos aprovados as referencias trocam juntas --
            # falha nao deixa metade aplicada nem liga rede.
            restored = OfflineBrain.restore_state(
                snap["brain"], index=brain.index,
                arms=brain.arms, sanitizer=brain.sanitizer,
                model=brain.model)
            prepared = EmbeddedSurface(
                content=surface._content, host=surface.host)
            prepared._index = surface._index
            prepared.restore(snap["surface"])
            self.surface, self.brain = prepared, restored
            return {"restored": True, "online": restored.online,
                    "pending": len(restored.pending),
                    "cache": restored.cache.stats(),
                    "state": self._clean_state(prepared.state())}
        if op == "sanitize_content":
            text = req["text"]
            if not isinstance(text, str) or len(text) > 100_000:
                raise ValueError("text must be text <=100000")
            # Privacidade ANTES do guard de instrucao, mesma
            # regra do learn/open_cache: antes, credencial/PII/
            # termo privado em pagina voltava cru ao host --
            # unica leitura do contrato sem essa camada.
            sanitizer = self.brain.sanitizer if self.brain \
                else PrivacySanitizer()
            clean, redactions = \
                sanitizer.sanitize_content_report(
                    text, max_chars=100_000)
            sanitized = sanitize_page_content(clean)
            return {"content": sanitized["content"],
                    "flagged_count": len(sanitized["flagged"]),
                    "redactions": redactions}
        if op == "sanitize_query":
            brain = self._require_brain()
            if not isinstance(req["query"], str) \
                    or len(req["query"]) > 2000:
                raise ValueError("query must be text <=2000")
            # Mesmo sanitizer do ask (termos privados do
            # operador inclusos): preview == o que sairia.
            verdict = brain.sanitizer.sanitize(req["query"])
            return {"allowed": verdict["allowed"],
                    "query": verdict["query"],
                    "redactions": verdict["redactions"],
                    "reason": verdict["reason"]}
        if op == "learn":
            brain = self._require_brain()
            now = req.get("now", int(time.time()))
            if not all(isinstance(req[k], str) for k in
                       ("title", "body", "source")) \
                    or len(req["title"]) > 500 \
                    or len(req["body"]) > 20000 \
                    or not 1 <= len(req["source"]) <= 195 \
                    or not (req["title"] + req["body"]).strip():
                raise ValueError(
                    "title/body/source must be text "
                    "<=500/20000/195, source non-empty")
            if type(now) is not int or not 0 <= now <= 2**40:
                raise ValueError("now must be an int in 0..2**40")
            doc_id = brain.cache.learn(
                title=req["title"], body=req["body"],
                source=f"host:{req['source']}", now=now,
                sanitizer=brain.sanitizer)
            return {"learned": True, "cache_id": doc_id,
                    "source": brain.cache._docs[doc_id]["source"],
                    "cache": brain.cache.stats()}
        if op == "open_cache":
            brain = self._require_brain()
            now = req.get("now", int(time.time()))
            if not isinstance(req["cache_id"], str) \
                    or len(req["cache_id"]) > 64:
                raise ValueError("cache_id must be text <=64")
            if type(now) is not int or not 0 <= now <= 2**40:
                raise ValueError("now must be an int in 0..2**40")
            doc = brain.cache.open_doc(
                req["cache_id"], now=now,
                sanitizer=brain.sanitizer)
            if doc is None:
                raise ValueError("no such cache doc")
            return {"cache_id": doc["id"], "title": doc["title"],
                    "body": doc["body"], "source": doc["source"],
                    "learned_at": doc["learned_at"],
                    "flagged_count": doc["flagged_count"]}
        if op == "cache_list":
            brain = self._require_brain()
            now = req.get("now", int(time.time()))
            if type(now) is not int or not 0 <= now <= 2**40:
                raise ValueError("now must be an int in 0..2**40")
            return brain.cache.list_docs(
                now=now, limit=req.get("limit", 50),
                offset=req.get("offset", 0),
                sanitizer=brain.sanitizer)
        if op == "cache_search":
            brain = self._require_brain()
            now = req.get("now", int(time.time()))
            return brain.search_cache(
                req["query"], now=now,
                limit=req.get("limit", 5))
        if op == "prefetch":
            added = surface.prefetch(limit=req.get("limit", 16))
            return {"added": added,
                    "cache_size": surface.cache_size(),
                    "prefetch_hits": surface.prefetch_hits}
        if op == "open":
            surface.open(req["id"], as_tab=req.get("as_tab", False))
        elif op == "follow_link":
            surface.follow_link(req["index"],
                                as_tab=req.get("as_tab", False))
        elif op == "pin_tab":
            surface.pin_tab(req["id"])
        elif op == "close_space":
            surface.close_space(req["index"])
        elif op == "close_tab":
            surface.close_tab(req["index"])
        elif op == "switch_space":
            surface.switch_space(req["index"])
        elif op == "switch_tab":
            surface.switch_tab(req["index"])
        elif op == "back":
            surface.back()
        elif op == "forward":
            surface.forward()
        elif op == "restore":
            surface.restore(req["snapshot"])
        elif op == "snapshot":
            return surface.snapshot()
        return self._clean_state(surface.state())
