"""ACL experimental: DTN + recepcao passiva + gateway unidirecional.

Direcao aprovada por Lucas (2026-12-14): Aurix recebe conteudo por
canais que nao exigem conexao continua nem retorno -- broadcast
passivo, gateway de mao unica, data mule por arquivo e mesh local
quando houver contato -- com sincronizacao controlada e o Core
intocado (nada aqui altera o nucleo; aplicar = registrar no indice
local pela API publica existente, ou entregar a um sink do operador).

Estados de um bundle, sem atalho:
  recebida -> verificada -> confiavel -> aplicada
  (terminais: rejeitada, expirada)
- recebida: chegou por algum canal; ainda nao vale nada.
- verificada: estrutura estrita, limites, sem campo de credencial,
  digest confere, TTL/hops validos. Integridade acidental apenas.
- confiavel: proveniencia verificada contra fonte fixada (pinada).
  Sem verificador de proveniencia, ou sem pin, NUNCA promove:
  fail-closed, sem downgrade. O verificador de producao e o hibrido
  Ed25519+ML-DSA-65 de ``aurix.signing`` (extra opcional; ausente,
  nada vira confiavel). Um verificador injetado existe para
  simulacao/teste da maquina de estados e nao e claim criptografico.
- aplicada: confiavel + destino compativel (este no ou broadcast)
  + sink aceitou. Intermediario em custodia nunca aplica bundle
  enderecado a outro no. Atualizacao da mesma chave de payload
  so supersede se confiavel, mesma fonte do aplicada vigente e
  created_at estritamente maior (antigo rebaixa p/ confiavel);
  downgrade/igual/outra fonte nunca sobrescreve.
  Revogacao: tombstone (payload revoked=True, titulo/corpo/links
  vazios) confiavel, destino compativel, bundle source == payload
  source e created_at maior que o aplicada vigente remove do
  indice; aplicada da chave e o tombstone viram 'revogada'
  (terminal, nunca poda, conteudo revogado nao encaminha).
  Tombstone guarda a chave: replay created_at <= tombstone nunca
  reaplica; conteudo legitimo mais novo reaplica. Tombstone
  antes do conteudo guarda; forjado/outra fonte/downgrade/igual/
  entrada manual nao revogam; intermediario so custodia. Aplicar
  conteudo tambem exige bundle source == payload source (outra
  fonte so custodia). Sink customizado nao revoga (fica confiavel).
  Pressao de capacidade: confiavel despeja somente a 'verificada'
  mais antiga (contado em evicted_total/result['evicted']); sem
  verificada, tombstone/supersessao que substitui aplicada da
  propria chave purga o registro antigo dessa chave. Forjado,
  downgrade e custodia cheia nunca despejam; teto nunca excede.
  Despinagem: revalidate_trust() explicito reavalia proveniencia
  (no created_at) de confiavel/aplicada/revogada; quem nao confere
  mais rebaixa p/ verificada e aplicada sai do indice se a entrada
  confere com o payload (manual intacto). Re-pin + promote_pending
  reaplica. Sink customizado: estado rebaixa, conteudo do sink nao
  e removido (sem API de remocao).

DTN store-carry-forward: cada no guarda bundles, carrega offline e
entrega oportunisticamente em contatos intermitentes explicitos
(sem descoberta, sem centro), com TTL, limite de hops, custodia
registrada e deduplicacao por id+digest. Mesmo id com digest
diferente e conflito: rejeitado, nunca sobrescreve.

Sem credencial nem dado privado: payload e conteudo publico
{source,id,title,body,links}; campo com cara de credencial rejeita
o bundle inteiro. Fixtures/simulacao; nenhum radio, satelite,
broadcast real ou aparelho foi exercitado.
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import json
import os
import pathlib
import re
from typing import Any, Callable

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_CREDENTIAL_KEYS = {
    "api_key", "apikey", "password", "passwd", "token", "secret",
    "authorization", "cookie", "cookies", "credential", "credentials",
    "private_key", "seed",
}
_BUNDLE_KEYS = {"version", "bundle_id", "source", "destination",
                "created_at", "ttl_seconds", "max_hops", "hop_count",
                "payload", "digest", "attestation"}
_PAYLOAD_KEYS = {"source", "id", "title", "body", "links"}
_MAX_BODY, _MAX_TITLE, _MAX_FRAME = 20000, 500, 65536
STATES = ("recebida", "verificada", "confiavel", "aplicada",
          "revogada", "rejeitada", "expirada")


def _canonical(bundle: dict[str, Any]) -> bytes:
    core = {k: v for k, v in bundle.items()
            if k not in ("digest", "attestation", "hop_count")}
    return json.dumps(core, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def bundle_digest(bundle: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(bundle)).hexdigest()


def _has_credential_key(value: Any) -> bool:
    if isinstance(value, dict):
        return any(str(k).lower() in _CREDENTIAL_KEYS
                   or _has_credential_key(v)
                   for k, v in value.items())
    if isinstance(value, list):
        return any(_has_credential_key(v) for v in value)
    return False


def make_bundle(*, bundle_id: str, source: str, destination: str,
                payload: dict[str, Any], now: int,
                ttl_seconds: int = 86400, max_hops: int = 8,
                attest: Callable[[str, str], str] | None = None,
                keypair: Any = None) -> dict[str, Any]:
    """Cria bundle publico; assina/atesta se pedido (fail-closed).

    ``keypair`` usa o envelope hibrido de aurix.signing (levanta se
    o extra criptografico estiver ausente). ``attest`` e o gancho de
    simulacao: recebe (source, digest) e devolve a atestacao.
    """
    bundle = {"version": 1, "bundle_id": bundle_id, "source": source,
              "destination": destination, "created_at": now,
              "ttl_seconds": ttl_seconds, "max_hops": max_hops,
              "hop_count": 0, "payload": copy.deepcopy(payload)}
    bundle["digest"] = bundle_digest(bundle)
    if keypair is not None:
        from aurix.signing import sign_report
        bundle["attestation"] = {"kind": "hybrid",
                                 "envelope": sign_report(
                                     {"digest": bundle["digest"],
                                      "source": source}, keypair)}
    elif attest is not None:
        bundle["attestation"] = {"kind": "fixture",
                                 "value": attest(source,
                                                 bundle["digest"])}
    else:
        bundle["attestation"] = None
    reason = _structural_error(bundle, now)
    if reason:
        raise ValueError(f"invalid bundle: {reason}")
    return bundle


def _structural_error(bundle: Any, now: int) -> str | None:
    if not isinstance(bundle, dict) or set(bundle) != _BUNDLE_KEYS:
        return "keys"
    if bundle["version"] != 1:
        return "version"
    for field in ("bundle_id", "source"):
        if not isinstance(bundle[field], str) or \
                not _ID_RE.fullmatch(bundle[field]):
            return field
    if bundle["destination"] != "*" and (
            not isinstance(bundle["destination"], str)
            or not _ID_RE.fullmatch(bundle["destination"])):
        return "destination"
    for field, low, high in (("created_at", 0, 2**40),
                             ("ttl_seconds", 1, 30 * 86400),
                             ("max_hops", 0, 64), ("hop_count", 0, 64)):
        if type(bundle[field]) is not int or \
                not low <= bundle[field] <= high:
            return field
    if bundle["hop_count"] > bundle["max_hops"]:
        return "hops"
    payload = bundle["payload"]
    if not isinstance(payload, dict) or set(payload) not in (
            _PAYLOAD_KEYS, _PAYLOAD_KEYS | {"revoked"}):
        return "payload_keys"
    if "revoked" in payload and (payload["revoked"] is not True
                                 or payload["title"] != ""
                                 or payload["body"] != ""
                                 or payload["links"] != []):
        return "tombstone_shape"
    if _has_credential_key(payload):
        return "credential_field"
    if not isinstance(payload["source"], str) or \
            not _ID_RE.fullmatch(payload["source"]) or \
            not isinstance(payload["id"], str) or \
            not _ID_RE.fullmatch(payload["id"]) or \
            not isinstance(payload["title"], str) or \
            len(payload["title"]) > _MAX_TITLE or \
            not isinstance(payload["body"], str) or \
            len(payload["body"]) > _MAX_BODY or \
            not isinstance(payload["links"], list) or \
            len(payload["links"]) > 200 or \
            not all(isinstance(x, str) and _ID_RE.fullmatch(x)
                    for x in payload["links"]):
        return "payload"
    if not isinstance(bundle["digest"], str) or \
            not hmac.compare_digest(bundle["digest"],
                                    bundle_digest(bundle)):
        return "digest"
    if now > bundle["created_at"] + bundle["ttl_seconds"]:
        return "expired"
    if bundle["created_at"] > now + 3600:
        return "future"
    return None


class HybridProvenanceVerifier:
    """Producao: envelope hibrido contra chave publica pinada.

    ``trusted``: source -> public_keys pinadas (fora de banda).
    Sem pin para a fonte, sem extra criptografico, ou envelope
    adulterado/downgrade: False. Nunca degrada para so-digest.
    """

    def __init__(self, trusted: dict[str, dict[str, str]]) -> None:
        self.trusted = dict(trusted)

    def __call__(self, bundle: dict[str, Any]) -> bool:
        pinned = self.trusted.get(bundle.get("source", ""))
        att = bundle.get("attestation")
        if pinned is None or not isinstance(att, dict) or \
                att.get("kind") != "hybrid":
            return False
        try:
            from aurix.signing import verify_signed_report
            envelope = att["envelope"]
            if envelope.get("digest") != bundle["digest"] or \
                    envelope.get("source") != bundle["source"]:
                return False
            return bool(verify_signed_report(
                envelope, require_hybrid=True,
                trusted_public_keys=pinned)["valid"])
        except Exception:
            return False


class FixtureProvenanceVerifier:
    """SIMULACAO apenas: HMAC com chave de fixture em memoria.

    Prova a maquina de estados e a rejeicao de forjado; NAO e
    proveniencia de broadcast (quem tem a chave forja) e nao deve
    ser usado fora de teste/simulacao. Producao: hibrido pinado.
    """

    def __init__(self, keys: dict[str, bytes]) -> None:
        self._keys = dict(keys)

    def attest(self, source: str, digest: str) -> str:
        return hmac.new(self._keys[source], digest.encode(),
                        hashlib.sha256).hexdigest()

    def __call__(self, bundle: dict[str, Any]) -> bool:
        key = self._keys.get(bundle.get("source", ""))
        att = bundle.get("attestation")
        if key is None or not isinstance(att, dict) or \
                att.get("kind") != "fixture" or \
                not isinstance(att.get("value"), str):
            return False
        expected = hmac.new(key, bundle["digest"].encode(),
                            hashlib.sha256).hexdigest()
        return hmac.compare_digest(att["value"], expected)


class SecurityBoundary:
    """Fronteira: valida, verifica proveniencia, decide promocao."""

    def __init__(self, verifier: Callable[[dict[str, Any]], bool]
                 | None = None) -> None:
        # Sem verificador: nada vira confiavel (fail-closed).
        self.verifier = verifier

    def evaluate(self, bundle: Any, *, now: int) -> tuple[str, str]:
        """(estado alcancado, motivo) sem aplicar nada."""
        reason = _structural_error(bundle, now)
        if reason == "expired":
            return "expirada", reason
        if reason:
            return "rejeitada", reason
        if self.verifier is None:
            return "verificada", "sem_verificador_proveniencia"
        try:
            trusted = bool(self.verifier(bundle))
        except Exception:
            trusted = False
        if not trusted:
            return "verificada", "proveniencia_nao_confiavel"
        return "confiavel", "proveniencia_ok"


def _applied_state(bundle: dict[str, Any]) -> str:
    return "revogada" if bundle["payload"].get("revoked") \
        else "aplicada"


class DTNNode:
    """No store-carry-forward com custodia e sincronizacao controlada.

    ``sink`` recebe o payload de bundle confiavel enderecado a este
    no (ou broadcast) e devolve True se aplicou; padrao: registrar
    no ContentIndex dado. Core intocado: so APIs publicas existentes.
    """

    def __init__(self, name: str, boundary: SecurityBoundary,
                 *, index: Any = None,
                 sink: Callable[[dict[str, Any]], bool] | None = None,
                 capacity: int = 10000) -> None:
        if not _ID_RE.fullmatch(name):
            raise ValueError("invalid node name")
        if type(capacity) is not int or not 1 <= capacity <= 10000:
            raise ValueError("capacity must be an int in 1..10000")
        self.name, self.boundary, self.index = name, boundary, index
        self.capacity = capacity
        self._sink = sink
        self._store: dict[str, dict[str, Any]] = {}
        # Despejos sob pressao (verificada/registro da propria
        # chave substituida); contador local, nao persiste.
        self.evicted_total = 0

    # -- recepcao / estados -------------------------------------------
    def _replaceable_olds(self, bundle: dict[str, Any]) -> list[str]:
        """Ids de aplicada da propria chave que este bundle de fato
        substitui/revoga (espelha _apply sem mutar); [] se nao."""
        payload = bundle["payload"]
        if self._sink is not None or self.index is None or \
                bundle["source"] != payload["source"] or \
                bundle["destination"] not in ("*", self.name):
            return []
        olds = self._key_records(payload, ("aplicada",))
        if not olds or any(r["bundle"]["source"] != bundle["source"]
                           for r in olds):
            return []
        entry = self.index.get(payload["source"], payload["id"])
        tombs = [r for r in self._key_records(payload, ("revogada",))
                 if r["bundle"]["payload"].get("revoked")]
        newest_old = max(r["bundle"]["created_at"] for r in olds)
        if payload.get("revoked"):
            if bundle["created_at"] <= newest_old or (
                    tombs and bundle["created_at"] < max(
                        r["bundle"]["created_at"] for r in tombs)):
                return []
            if entry is not None and not any(
                    entry["title"] == r["bundle"]["payload"]["title"]
                    and entry["body"] == r["bundle"]["payload"]["body"]
                    and entry["links"]
                    == r["bundle"]["payload"]["links"] for r in olds):
                return []  # manual/divergente protegido
        else:
            if entry is None or (tombs and bundle["created_at"] <= max(
                    r["bundle"]["created_at"] for r in tombs)):
                return []
            identical = entry["title"] == payload["title"] and \
                entry["body"] == payload["body"] and \
                entry["links"] == payload["links"]
            if not identical and bundle["created_at"] <= newest_old:
                return []
        return [r["bundle"]["bundle_id"] for r in olds]

    def receive(self, bundle: Any, *, now: int,
                via: str = "contato") -> dict[str, Any]:
        record = {"state": "recebida", "via": via, "custody": [self.name],
                  "reason": "", "bundle": copy.deepcopy(bundle)
                  if isinstance(bundle, dict) else None}
        bid = bundle.get("bundle_id") if isinstance(bundle, dict) else None
        state, reason = self.boundary.evaluate(bundle, now=now)
        record["state"], record["reason"] = state, reason
        if isinstance(bid, str) and bid in self._store:
            old = self._store[bid]
            # Integridade/validade ANTES de deduplicar (desenho
            # BPv7/BPSec): copia adulterada/expirada com id ja
            # conhecido e rejeitada/expirada, nunca "duplicada";
            # o registro original nunca e sobrescrito.
            if state in ("rejeitada", "expirada"):
                return {"bundle_id": bid, "state": state,
                        "reason": reason, "duplicate": False}
            if old["bundle"]["digest"] != bundle.get("digest"):
                return {"bundle_id": bid, "state": "rejeitada",
                        "reason": "conflito_id_digest", "duplicate": False}
            if state != "confiavel" and old["state"] in (
                    "confiavel", "aplicada", "revogada"):
                # Mesmo id/digest mas proveniencia nao confere:
                # copia adulterada, nao duplicado legitimo.
                return {"bundle_id": bid, "state": "rejeitada",
                        "reason": "proveniencia_adulterada",
                        "duplicate": False}
            if state == "confiavel" and old["state"] == "verificada":
                # Copia atestada promove o registro guardado sem
                # atestacao (mesmo id/digest): aplica uma unica vez.
                old["bundle"] = copy.deepcopy(bundle)
                old["state"] = _applied_state(bundle) if \
                    bundle["destination"] in ("*", self.name) \
                    and self._apply(bundle) else "confiavel"
                old["reason"] = "promocao_copia_atestada"
                return {"bundle_id": bid, "state": old["state"],
                        "reason": old["reason"], "duplicate": False}
            return {"bundle_id": bid, "state": old["state"],
                    "reason": "duplicado", "duplicate": True}
        evicted = 0
        pending_purge: list[str] = []
        if state not in ("rejeitada", "expirada") and \
                len(self._store) >= self.capacity:
            # Teto vivo = teto de restore. Sob pressao, confiavel
            # despeja so a verificada mais antiga; sem verificada,
            # substituto da propria chave purga o antigo dela apos
            # aplicar. Forjado/downgrade/custodia: recusa explicita.
            # Duplicado acima responde do registro existente.
            if state == "confiavel":
                victim = next((k for k, r in self._store.items()
                               if r["state"] == "verificada"), None)
                if victim is not None:
                    del self._store[victim]
                    evicted = 1
                else:
                    pending_purge = self._replaceable_olds(bundle)
            if not evicted and not pending_purge:
                return {"bundle_id": bid, "state": "rejeitada",
                        "reason": "capacidade", "duplicate": False}
        if state == "confiavel" and bundle["destination"] in (
                "*", self.name):
            record["state"] = _applied_state(bundle) \
                if self._apply(bundle) else "confiavel"
            if record["state"] == "confiavel":
                record["reason"] = "sink_recusou_ou_duplicado"
        # expirada nao armazena (como rejeitada): replay vencido
        # nao pode reencher a capacidade que a poda liberou.
        if isinstance(bid, str) and state not in (
                "rejeitada", "expirada"):
            self._store[bid] = record
        if pending_purge:
            if record["state"] in ("aplicada", "revogada"):
                # Antigo substituido/revogado sai; guarda tombstone
                # ou nova aplicada barra replay do purgado.
                for old_id in pending_purge:
                    self._store.pop(old_id, None)
                evicted = len(pending_purge)
            else:  # aplicar falhou: teto manda, nada fica
                self._store.pop(bid, None)
                return {"bundle_id": bid, "state": "rejeitada",
                        "reason": "capacidade", "duplicate": False}
        self.evicted_total += evicted
        result = {"bundle_id": bid, "state": record["state"],
                  "reason": record["reason"], "duplicate": False}
        if evicted:
            result["evicted"] = evicted
        return result

    def _key_records(self, payload: dict[str, Any],
                     states: tuple[str, ...]) -> list[dict[str, Any]]:
        return [r for r in self._store.values()
                if r["state"] in states
                and r["bundle"]["payload"]["source"]
                == payload["source"]
                and r["bundle"]["payload"]["id"] == payload["id"]]

    def _apply(self, bundle: dict[str, Any]) -> bool:
        payload = bundle["payload"]
        if self._sink is not None:
            # Sink decide conteudo; tombstone nao revoga via sink.
            return not payload.get("revoked") and bool(
                self._sink(copy.deepcopy(payload)))
        if self.index is None or bundle["source"] != payload["source"]:
            # Outra fonte so custodia: nao aplica nem revoga chave
            # alheia, nem guarda tombstone contra o dono.
            return False
        tombs = [r for r in self._key_records(payload, ("revogada",))
                 if r["bundle"]["payload"].get("revoked")]
        if payload.get("revoked"):
            olds = self._key_records(payload, ("aplicada",))
            entry = self.index.get(payload["source"], payload["id"])
            if any(r["bundle"]["source"] != bundle["source"]
                   for r in olds):
                return False
            if olds and bundle["created_at"] <= max(
                    r["bundle"]["created_at"] for r in olds):
                return False  # downgrade/igual nao revoga
            if tombs and bundle["created_at"] < max(
                    r["bundle"]["created_at"] for r in tombs):
                return False  # tombstone velho nao vira guarda
            if entry is not None and not any(
                    entry["title"] == r["bundle"]["payload"]["title"]
                    and entry["body"]
                    == r["bundle"]["payload"]["body"]
                    and entry["links"]
                    == r["bundle"]["payload"]["links"] for r in olds):
                return False  # manual/divergente protegido
            if entry is not None:
                try:
                    self.index.remove(payload["source"],
                                      payload["id"])
                except (ValueError, AttributeError):
                    return False
            for record in olds:
                record["state"] = "revogada"
                record["reason"] = "revogada"
            return True
        if tombs and bundle["created_at"] <= max(
                r["bundle"]["created_at"] for r in tombs):
            return False  # guarda: replay revogado nao ressuscita
        try:
            self.index.register(payload["source"], payload["id"],
                                title=payload["title"],
                                body=payload["body"],
                                links=list(payload["links"]))
            return True
        except ValueError:
            pass
        # Supersessao: chave ja indexada so troca por bundle
        # confiavel da MESMA fonte do(s) aplicada(s) da chave e
        # created_at estritamente maior. Downgrade/igual/outra
        # fonte/entrada sem bundle aplicada (manual/aprendida)
        # nunca sobrescreve. Reemissao identica da mesma fonte
        # aplica idempotente. Antigos rebaixam p/ confiavel
        # (custodia segue; restore so cobra payload do aplicada).
        entry = self.index.get(payload["source"], payload["id"])
        olds = self._key_records(payload, ("aplicada",))
        if entry is None or not olds or any(
                r["bundle"]["source"] != bundle["source"]
                for r in olds):
            return False
        if entry["title"] == payload["title"] and \
                entry["body"] == payload["body"] and \
                entry["links"] == payload["links"]:
            return True
        if bundle["created_at"] <= max(
                r["bundle"]["created_at"] for r in olds):
            return False
        try:
            self.index.replace(payload["source"], payload["id"],
                               title=payload["title"],
                               body=payload["body"],
                               links=list(payload["links"]))
        except (ValueError, AttributeError):
            return False
        for record in olds:
            record["state"] = "confiavel"
            record["reason"] = "substituida"
        return True

    def promote_pending(self, *, now: int) -> int:
        """Reavalia verificados (ex.: pin chegou depois); retorna
        quantos viraram confiavel/aplicada. Forjado continua fora."""
        promoted = 0
        for record in self._store.values():
            if record["state"] != "verificada":
                continue
            state, reason = self.boundary.evaluate(record["bundle"],
                                                   now=now)
            record["reason"] = reason
            if state == "confiavel":
                bundle = record["bundle"]
                record["state"] = _applied_state(bundle) if \
                    bundle["destination"] in ("*", self.name) \
                    and self._apply(bundle) else "confiavel"
                promoted += 1
            elif state in ("rejeitada", "expirada"):
                record["state"] = state
        return promoted

    def revalidate_trust(self, *, now: int) -> dict[str, int]:
        """Despinagem/rotacao: reavalia confiavel/aplicada/revogada
        contra a fronteira atual. Proveniencia no created_at, como
        restore: aplicada expirada mas confiavel fica. Despinado
        rebaixa p/ verificada (contato volta a ser decisao do par)
        e aplicada sai do indice se entrada == payload."""
        if type(now) is not int or not 0 <= now <= 2**40:
            raise ValueError("now must be an int in 0..2**40")
        demoted = removed = kept = 0
        for record in self._store.values():
            if record["state"] not in ("confiavel", "aplicada",
                                       "revogada"):
                continue
            bundle = record["bundle"]
            state, _ = self.boundary.evaluate(
                bundle, now=bundle["created_at"])
            if state == "confiavel":
                kept += 1
                continue
            if record["state"] == "aplicada" and \
                    self._sink is None and self.index is not None and \
                    bundle["source"] == bundle["payload"]["source"]:
                payload = bundle["payload"]
                entry = self.index.get(payload["source"],
                                       payload["id"])
                if entry is not None and \
                        entry["title"] == payload["title"] and \
                        entry["body"] == payload["body"] and \
                        entry["links"] == payload["links"]:
                    try:
                        self.index.remove(payload["source"],
                                          payload["id"])
                        removed += 1
                    except (ValueError, AttributeError):
                        pass
            record["state"] = "verificada"
            record["reason"] = "proveniencia_revogada"
            demoted += 1
        return {"demoted": demoted, "removed_from_index": removed,
                "kept": kept}

    def expire_sweep(self, *, now: int) -> dict[str, int]:
        """Manutencao explicita: vencido sai, aplicada fica.

        verificada/confiavel alem do TTL viram expirada e todo
        registro expirada e podado (replay continua expirada pelo
        TTL, sem precisar do registro), liberando capacidade.
        aplicada/revogada NUNCA podam: dedup, guarda tombstone e
        indice. Nada expira/poda sozinho fora desta chamada.
        """
        if type(now) is not int or not 0 <= now <= 2**40:
            raise ValueError("now must be an int in 0..2**40")
        expired = 0
        for record in self._store.values():
            bundle = record["bundle"]
            if record["state"] in ("verificada", "confiavel") and \
                    now > bundle["created_at"] + bundle["ttl_seconds"]:
                record["state"], record["reason"] = "expirada", "expired"
                expired += 1
        purged = [bid for bid, r in self._store.items()
                  if r["state"] == "expirada"]
        for bid in purged:
            del self._store[bid]
        return {"expired": expired, "purged": len(purged),
                "kept_aplicada": self.counts()["aplicada"]}

    # -- DTN: contato oportunista / mesh local explicito --------------
    def _stale_record(self, record: dict[str, Any]) -> bool:
        """Substituida ou barrado pela guarda (aplicada/tombstone
        mais nova da mesma chave/fonte): conteudo stale nao
        viaja -- se o novo expirar no caminho, o velho nao pode
        seguir sozinho e aplicar em par que nunca viu o novo.
        Despinada verificada e confianca local: viaja, o par
        decide pela fronteira dele."""
        if record["state"] == "confiavel" \
                and record["reason"] == "substituida":
            return True
        payload = record["bundle"]["payload"]
        if record["state"] == "aplicada" or payload.get("revoked"):
            return False
        for guard in self._store.values():
            gp = guard["bundle"]["payload"]
            if (guard["state"] == "aplicada"
                    or (guard["state"] == "revogada"
                        and gp.get("revoked"))) \
                    and gp["source"] == payload["source"] \
                    and gp["id"] == payload["id"] \
                    and guard["bundle"]["source"] \
                    == payload["source"] \
                    and (guard["bundle"]["created_at"]
                         > record["bundle"]["created_at"]
                         or (gp.get("revoked")
                             and guard["bundle"]["created_at"]
                             == record["bundle"]["created_at"])):
                return True
        return False

    def contact(self, other: "DTNNode", *, now: int) -> dict[str, int]:
        """Troca oportunista num contato intermitente (ambos sentidos
        so porque houve contato fisico/local; broadcast nao usa isto).
        Entrega o que o outro nao tem, respeita TTL/hops, registra
        custodia no receptor. Idempotente."""
        moved = {"sent": 0, "received": 0}
        for src, dst, key in ((self, other, "sent"),
                              (other, self, "received")):
            for bid, record in list(src._store.items()):
                bundle = record["bundle"]
                # Ja tem: so entrega de novo se for copia atestada
                # capaz de promover registro ainda verificada.
                promotable = bid in dst._store and \
                    dst._store[bid]["state"] == "verificada" and \
                    record["state"] in ("confiavel", "aplicada",
                                        "revogada")
                if record["state"] in ("rejeitada", "expirada") or \
                        src._stale_record(record) or \
                        (record["state"] == "revogada" and not
                         bundle["payload"].get("revoked")) or \
                        (bid in dst._store and not promotable) or \
                        bundle["hop_count"] >= bundle["max_hops"] or \
                        now > bundle["created_at"] + bundle["ttl_seconds"]:
                    continue
                forwarded = copy.deepcopy(bundle)
                forwarded["hop_count"] += 1
                result = dst.receive(forwarded, now=now,
                                     via=f"contato:{src.name}")
                if result["state"] != "rejeitada":
                    dst._store[bid]["custody"] = \
                        record["custody"] + [dst.name]
                    moved[key] += 1
        return moved

    @classmethod
    def mesh_round(cls, nodes: list["DTNNode"], *, now: int) -> int:
        """Mesh local quando houver: anel de nos explicitos, sem
        descoberta nem centro. Retorna contatos feitos."""
        if len(nodes) < 2:
            raise ValueError("mesh needs at least 2 explicit nodes")
        for i, node in enumerate(nodes):
            node.contact(nodes[(i + 1) % len(nodes)], now=now)
        return len(nodes)

    # -- consulta ------------------------------------------------------
    def state_of(self, bundle_id: str) -> str | None:
        record = self._store.get(bundle_id)
        return None if record is None else record["state"]

    def custody_of(self, bundle_id: str) -> list[str]:
        record = self._store.get(bundle_id)
        return [] if record is None else list(record["custody"])

    def counts(self) -> dict[str, int]:
        out = {state: 0 for state in STATES}
        for record in self._store.values():
            out[record["state"]] += 1
        return out

    def held_bundles(self, *, now: int | None = None
                     ) -> list[dict[str, Any]]:
        """Copias exportaveis (mule/gateway/frames).

        Revogado/substituido/barrado nao sai (nao ressuscita
        stale); tombstone sai como guarda. Sem hops nao sai
        nunca e vencido em ``now`` nao sai -- contato ja barrava
        os dois, held era o bypass (max_hops=0 local aplicava
        no par via frames). Exportar consome 1 hop na copia,
        como contato: ultimo hop aplica no par, nao reexporta.
        Sem ``now`` nao ha relogio p/ TTL (uso direto do
        componente); host exporta sempre com relogio.
        """
        if now is not None and (type(now) is not int
                                or not 0 <= now <= 2**40):
            raise ValueError("now must be an int in 0..2**40")
        out = []
        for record in self._store.values():
            bundle = record["bundle"]
            if record["state"] in ("rejeitada", "expirada") \
                    or self._stale_record(record) \
                    or (record["state"] == "revogada" and not
                        bundle["payload"].get("revoked")) \
                    or bundle["hop_count"] >= bundle["max_hops"] \
                    or (now is not None and now >
                        bundle["created_at"] + bundle["ttl_seconds"]):
                continue
            forwarded = copy.deepcopy(bundle)
            forwarded["hop_count"] += 1
            out.append(forwarded)
        return out

    # -- restart: snapshot/restore sem reaplicar ----------------------
    def snapshot_state(self) -> dict[str, Any]:
        """Bundles+estados+custodia p/ restart do host.

        Checksum SHA-256 sem chave detecta corrupcao/adulteracao
        ingenua; NAO e autenticacao. Por isso o restore REAVALIA
        cada bundle na fronteira: estado alegado no arquivo nunca
        promove ninguem (forjado alegando 'aplicada' rebaixa).
        """
        state = {"version": 1, "kind": "aurix-acl-node",
                 "name": self.name, "capacity": self.capacity,
                 "records": [{"bundle": copy.deepcopy(r["bundle"]),
                              "state": r["state"],
                              "custody": list(r["custody"]),
                              "via": r["via"], "reason": r["reason"]}
                             for _, r in sorted(self._store.items())]}
        state["checksum"] = hashlib.sha256(json.dumps(
            state, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode()).hexdigest()
        return state

    @classmethod
    def restore_state(cls, state: Any, *, boundary: SecurityBoundary,
                      now: int, index: Any = None,
                      sink: Callable[[dict[str, Any]], bool] | None
                      = None) -> "DTNNode":
        """No novo ou ValueError; nada meio-restaurado, sink nunca
        chamado (aplicado nao reaplica). 'aplicada' so sobrevive se
        a proveniencia reavaliada confere e o destino e este no/
        broadcast -- mesmo ja expirado (ja foi aplicado; contato
        segue barrando encaminhamento por TTL). 'confiavel' idem;
        'verificada' nao promove sozinha (promote_pending explicito);
        expirado nao revive."""
        if not isinstance(state, dict) or set(state) not in (
                {"version", "kind", "name", "records", "checksum"},
                {"version", "kind", "name", "capacity", "records",
                 "checksum"}) \
                or state["version"] != 1 \
                or state["kind"] != "aurix-acl-node" \
                or not isinstance(state["name"], str) \
                or not _ID_RE.fullmatch(state["name"]) \
                or type(state.get("capacity", 10000)) is not int \
                or not 1 <= state.get("capacity", 10000) <= 10000 \
                or not isinstance(state["records"], list) \
                or len(state["records"]) > state.get("capacity", 10000) \
                or not isinstance(state["checksum"], str) \
                or not hmac.compare_digest(state["checksum"],
                    hashlib.sha256(json.dumps(
                        {k: v for k, v in state.items()
                         if k != "checksum"}, sort_keys=True,
                        ensure_ascii=False,
                        separators=(",", ":")).encode()).hexdigest()):
            raise ValueError("invalid or tampered acl snapshot")
        node = cls(state["name"], boundary, index=index, sink=sink,
                   capacity=state.get("capacity", 10000))
        for rec in state["records"]:
            if not isinstance(rec, dict) or set(rec) != {
                    "bundle", "state", "custody", "via", "reason"} \
                    or rec["state"] not in ("verificada", "confiavel",
                                            "aplicada", "revogada",
                                            "expirada") \
                    or not isinstance(rec["custody"], list) \
                    or not 1 <= len(rec["custody"]) <= 65 \
                    or not all(isinstance(c, str)
                               and _ID_RE.fullmatch(c)
                               for c in rec["custody"]) \
                    or rec["custody"][-1] != node.name \
                    or not isinstance(rec["via"], str) \
                    or len(rec["via"]) > 128 \
                    or not isinstance(rec["reason"], str) \
                    or len(rec["reason"]) > 128:
                raise ValueError("invalid acl snapshot record")
            bundle = rec["bundle"]
            bid = bundle.get("bundle_id") \
                if isinstance(bundle, dict) else None
            if not isinstance(bid, str) or bid in node._store:
                raise ValueError("invalid or duplicate bundle id")
            evaluated, reason = boundary.evaluate(bundle, now=now)
            if evaluated == "rejeitada":
                raise ValueError(f"invalid bundle in snapshot: {reason}")
            claimed = rec["state"]
            if claimed in ("aplicada", "revogada"):
                # revogada so p/ tombstone ou conteudo revogado por
                # tombstone guardado; alegacao solta rebaixa.
                if claimed == "revogada" and not (
                        bundle["payload"].get("revoked") or any(
                            r["state"] == "revogada" and r["bundle"]
                            ["payload"].get("revoked") and r["bundle"]
                            ["payload"]["source"]
                            == bundle["payload"]["source"] and
                            r["bundle"]["payload"]["id"]
                            == bundle["payload"]["id"] for r in
                            state["records"] if isinstance(r, dict)
                            and isinstance(r.get("bundle"), dict)
                            and isinstance(r["bundle"].get("payload"),
                                           dict))):
                    claimed = "confiavel"
                # Proveniencia sem o relogio: expirado depois de
                # aplicado continua aplicado; forjado, nunca.
                at_birth, _ = boundary.evaluate(
                    bundle, now=bundle["created_at"])
                if at_birth == "confiavel" and bundle["destination"] \
                        in ("*", node.name):
                    final = claimed
                elif evaluated == "confiavel":
                    final = "confiavel"  # intermediario nao aplica
                else:
                    final = evaluated
            elif claimed == "confiavel":
                final = "confiavel" if evaluated == "confiavel" \
                    else evaluated
            elif claimed == "expirada":
                final = "expirada"
            else:  # verificada: nao promove nem revive
                final = "expirada" if evaluated == "expirada" \
                    else "verificada"
            node._store[bid] = {
                "state": final, "via": rec["via"],
                "custody": list(rec["custody"]),
                "reason": reason if final != claimed else rec["reason"],
                "bundle": copy.deepcopy(bundle)}
        return node


class PassiveReceiver:
    """Interface de recepcao passiva broadcast: so entra, nunca sai.

    Nao ha ack, resposta, pedido de retransmissao nem qualquer canal
    de retorno: ``receive_frames`` devolve apenas contagens locais.
    Quem transmite nao sabe quem recebeu -- e o ponto do desenho.
    """

    def __init__(self, node: DTNNode) -> None:
        self.node = node

    def receive_frames(self, frames: list[str], *, now: int
                       ) -> dict[str, int]:
        counts = {state: 0 for state in STATES}
        counts["duplicada"] = 0
        for frame in frames:
            bundle = decode_frame(frame)
            if bundle is None:
                counts["rejeitada"] += 1
                continue
            result = self.node.receive(bundle, now=now, via="broadcast")
            counts["duplicada" if result.get("duplicate")
                   else result["state"]] += 1
        return counts


def encode_frame(bundle: dict[str, Any]) -> str:
    frame = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    if len(frame) > _MAX_FRAME:
        raise ValueError("frame too large")
    return frame


def decode_frame(frame: Any) -> dict[str, Any] | None:
    if not isinstance(frame, str) or len(frame) > _MAX_FRAME:
        return None
    try:
        data = json.loads(frame)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


class OneWayGateway:
    """Gateway unidirecional: exporta quadros OU importa quadros.

    Duas faces separadas de proposito: ``export_frames`` (lado que
    emite para o canal de mao unica) e ``import_frames`` (lado que
    recebe passivamente). Nenhum metodo faz ida-e-volta, pede ack ou
    abre sessao; sincronizacao e controlada pela fronteira de
    seguranca do no receptor, nao pelo gateway.
    """

    @staticmethod
    def export_frames(bundles: list[dict[str, Any]]) -> list[str]:
        return [encode_frame(b) for b in bundles]

    @staticmethod
    def import_frames(receiver: PassiveReceiver, frames: list[str],
                      *, now: int) -> dict[str, int]:
        return receiver.receive_frames(frames, now=now)


class DataMule:
    """Data mule por arquivo: bundles viajam num arquivo (USB, pasta
    compartilhada, cartao). Escrita atomica, leitura limitada;
    arquivo adulterado nao aplica nada alem do que a fronteira
    aprovar bundle a bundle."""

    @staticmethod
    def export_to_file(bundles: list[dict[str, Any]], path: Any) -> int:
        frames = OneWayGateway.export_frames(bundles)
        target = pathlib.Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps({"version": 1, "frames": frames}),
                       encoding="utf-8")
        os.replace(tmp, target)
        return len(frames)

    @staticmethod
    def import_from_file(receiver: PassiveReceiver, path: Any,
                         *, now: int) -> dict[str, int]:
        target = pathlib.Path(path)
        if target.is_symlink() or not target.is_file() or \
                target.stat().st_size > 4_000_000:
            raise ValueError("mule file must be a regular bounded file")
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("mule file is not valid JSON") from exc
        if not isinstance(data, dict) or set(data) != {"version",
                                                      "frames"} or \
                data["version"] != 1 or \
                not isinstance(data["frames"], list) or \
                len(data["frames"]) > 1000:
            raise ValueError("invalid mule file shape")
        return receiver.receive_frames(data["frames"], now=now)
