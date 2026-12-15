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
externa retornam erro codificado SEM mudar estado e sem fetch
(nao existe fetch aqui: conteudo e' local, offline por construcao).
O host renderiza ``state``; o Aurix nunca executa codigo do host
nem obedece instrucao vinda de conteudo de pagina.
"""

from __future__ import annotations

import json
from typing import Any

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
    "prefetch": {"limit"},
    "back": set(),
    "forward": set(),
    "state": set(),
    "snapshot": set(),
    "restore": {"snapshot"},
}
_REQUIRED = {"search": {"query"}, "open": {"id"},
             "follow_link": {"index"}, "pin_tab": {"id"},
             "close_space": {"index"}, "close_tab": {"index"},
             "restore": {"snapshot"}}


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
                        "not_found", "invalid"],
        "guarantees": [
            "offline local content only; external URLs refused, "
            "never fetched",
            "malformed/unknown requests change no state",
            "each host instance has independent navigation state",
            "page content is untrusted data, never instruction",
            "search hits carry open_id: pass it verbatim to "
            "open/pin_tab (id alone is source-local)",
            "close_tab index addresses tabs, close_space "
            "addresses spaces; prefetch is local-only, bounded",
        ],
    }


class HostContract:
    """Um host (ex.: AEGIS) falando com uma EmbeddedSurface."""

    def __init__(self, surface: EmbeddedSurface) -> None:
        if not isinstance(surface, EmbeddedSurface):
            raise ValueError("surface must be an EmbeddedSurface")
        self.surface = surface

    @classmethod
    def from_index(cls, index: Any, *, host: str | None = None
                   ) -> "HostContract":
        return cls(EmbeddedSurface.from_index(index, host=host))

    def _error(self, code: str, message: str) -> dict[str, Any]:
        return {"version": CONTRACT_VERSION, "ok": False,
                "error": {"code": code, "message": message}}

    def handle(self, request: Any) -> dict[str, Any]:
        """Nunca levanta p/ entrada do host; erro e' envelope."""
        if not isinstance(request, dict) \
                or not all(isinstance(k, str) for k in request):
            return self._error("invalid_request",
                               "request must be a JSON object")
        if request.get("version") != CONTRACT_VERSION:
            return self._error("unsupported_version",
                               "version must be 1")
        op = request.get("op")
        if op not in _OPS:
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
            # open_id is the only id open/pin_tab accept; hosts
            # must not have to guess the source--id qualification.
            return [{**hit,
                     "open_id": f"{hit['source']}--{hit['id']}"}
                    for hit in hits]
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
        elif op == "back":
            surface.back()
        elif op == "forward":
            surface.forward()
        elif op == "restore":
            surface.restore(req["snapshot"])
        elif op == "snapshot":
            return surface.snapshot()
        return surface.state()
