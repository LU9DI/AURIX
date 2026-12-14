"""Structured Aurix <-> other-AI protocol (local peers first).

Vision (Lucas, 2026-12-14): Aurix communicates with other AIs
(GPT, Muse, Claude and others) without asking permission for
every exchange, not only in chat but inside its own internet /
surface. "Without permission" means inside the scope the user
already authorized -- never bypassing a service's terms, login,
captcha, rate limits or access controls.

This prototype is deliberately local/fixture-proven: an explicit
agent directory (no crawling, scraping, discovery of third-party
accounts, or central registry), capability cards publishable into
the offline ContentIndex so agents are discoverable/openable in
the EmbeddedSurface, and structured JSON messages exchanged with
explicitly configured transports. A remote (https_api) card is
refused unless its terms were acknowledged by the operator and a
transport was explicitly configured; offline mode refuses remote
cards outright. No real GPT/Claude/Gemini service is contacted by
this module and no interoperability with them is claimed: labels
are operator-assigned descriptions of configured peers.

Payloads are public-only by construction: credential/private
fields (nested) and secret-shaped values are refused before any
transport runs. Peer output is untrusted data: instruction-like
lines in results are flagged/sanitized, never obeyed.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from aurix.instruction_guard import sanitize_page_content
from aurix.offline import offline_enabled

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_LABELS = {"gpt", "claude", "gemini", "local", "outra", "aurix"}
_ENDPOINT_KINDS = {"local", "https_api", "manual"}
_KINDS = {"hello", "task", "result", "error", "ping"}
_FORBIDDEN_KEYS = {
    "api_key", "apikey", "password", "passwd", "token", "secret",
    "authorization", "cookie", "cookies", "credential", "credentials",
    "private", "email", "cpf", "cnpj", "phone", "telefone", "address",
    "endereco", "session", "bearer",
}
_SECRET_VALUE_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|Bearer\s+[A-Za-z0-9._-]{16,}|"
    r"ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)")
_MAX_PAYLOAD = 12000
_MAX_AGENTS = 1000


def _tokens(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def _check_public(value: Any, depth: int = 0) -> None:
    """Refuse credential/private fields and secret-shaped values."""
    if depth > 8:
        raise ValueError("payload nested too deep")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or \
                    key.lower().replace("-", "_") in _FORBIDDEN_KEYS:
                raise ValueError(
                    "agent payloads never carry credentials/private data")
            _check_public(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > 200:
            raise ValueError("payload list too large")
        for item in value:
            _check_public(item, depth + 1)
    elif isinstance(value, str):
        if _SECRET_VALUE_RE.search(value):
            raise ValueError("secret-shaped value refused before transport")
    elif value is not None and type(value) not in (int, float, bool):
        raise ValueError("payload must be plain JSON data")


@dataclass(frozen=True)
class AgentCard:
    """Public capability card of an explicitly configured peer."""

    agent_id: str
    label: str
    capabilities: list[str]
    description: str = ""
    endpoint_kind: str = "local"
    terms_acknowledged: bool = False
    languages: list[str] = field(default_factory=lambda: ["pt-BR"])

    def __post_init__(self) -> None:
        if not isinstance(self.agent_id, str) or \
                not _ID_RE.fullmatch(self.agent_id):
            raise ValueError("invalid agent_id")
        if self.label not in _LABELS:
            raise ValueError("label must be gpt/claude/gemini/local/outra")
        if not isinstance(self.capabilities, list) or \
                not 1 <= len(self.capabilities) <= 32 or \
                not all(isinstance(c, str) and _ID_RE.fullmatch(c)
                        for c in self.capabilities) or \
                len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("capabilities must be 1..32 unique ids")
        if not isinstance(self.description, str) or \
                len(self.description) > 500:
            raise ValueError("description must be text <= 500 chars")
        if self.endpoint_kind not in _ENDPOINT_KINDS:
            raise ValueError("endpoint_kind must be local/https_api/manual")
        if type(self.terms_acknowledged) is not bool:
            raise ValueError("terms_acknowledged must be a bool")
        if not isinstance(self.languages, list) or \
                len(self.languages) > 8 or \
                not all(isinstance(x, str) and len(x) <= 16
                        for x in self.languages):
            raise ValueError("languages must be <= 8 short tags")
        _check_public(self.description)

    def to_dict(self) -> dict[str, Any]:
        return {"agent_id": self.agent_id, "label": self.label,
                "capabilities": list(self.capabilities),
                "description": self.description,
                "endpoint_kind": self.endpoint_kind,
                "terms_acknowledged": self.terms_acknowledged,
                "languages": list(self.languages)}

    @classmethod
    def from_dict(cls, data: Any) -> AgentCard:
        keys = {"agent_id", "label", "capabilities", "description",
                "endpoint_kind", "terms_acknowledged", "languages"}
        if not isinstance(data, dict) or set(data) != keys:
            raise ValueError("invalid agent card shape")
        return cls(**data)


@dataclass(frozen=True)
class AgentMessage:
    """One structured, public-only message between agents."""

    message_id: str
    sender: str
    recipient: str
    kind: str
    scope: str
    payload: dict[str, Any]
    correlation_id: str | None = None
    version: int = 1
    flagged_instructions: int = 0

    def __post_init__(self) -> None:
        if type(self.version) is not int or self.version != 1:
            raise ValueError("unsupported agent message version")
        for name in ("message_id", "sender", "recipient", "scope"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _ID_RE.fullmatch(value):
                raise ValueError(f"invalid agent message {name}")
        if self.correlation_id is not None and (
                not isinstance(self.correlation_id, str)
                or not _ID_RE.fullmatch(self.correlation_id)):
            raise ValueError("invalid correlation_id")
        if self.kind not in _KINDS:
            raise ValueError(f"unsupported agent message kind: {self.kind!r}")
        if not isinstance(self.payload, dict):
            raise ValueError("agent payload must be a JSON object")
        _check_public(self.payload)
        if len(json.dumps(self.payload, ensure_ascii=False)) > _MAX_PAYLOAD:
            raise ValueError("agent payload must be <= 12000 chars JSON")
        if type(self.flagged_instructions) is not int or \
                self.flagged_instructions < 0:
            raise ValueError("invalid flagged_instructions")

    def to_dict(self) -> dict[str, Any]:
        return {"version": self.version, "message_id": self.message_id,
                "sender": self.sender, "recipient": self.recipient,
                "kind": self.kind, "scope": self.scope,
                "payload": self.payload,
                "correlation_id": self.correlation_id}

    @classmethod
    def from_dict(cls, data: Any) -> AgentMessage:
        keys = {"version", "message_id", "sender", "recipient", "kind",
                "scope", "payload", "correlation_id"}
        if not isinstance(data, dict) or set(data) != keys:
            raise ValueError("invalid agent message shape")
        return cls(message_id=data["message_id"], sender=data["sender"],
                   recipient=data["recipient"], kind=data["kind"],
                   scope=data["scope"], payload=data["payload"],
                   correlation_id=data["correlation_id"],
                   version=data["version"])


class AgentDirectory:
    """Explicit local directory: discovery without crawling/centre.

    Peers exist here only because the operator registered them.
    Cards can be published into the offline ContentIndex, making
    agents searchable/openable inside the Aurix surface itself.
    """

    def __init__(self) -> None:
        self._cards: dict[str, AgentCard] = {}

    def __len__(self) -> int:
        return len(self._cards)

    def register(self, card: AgentCard) -> None:
        if not isinstance(card, AgentCard):
            raise ValueError("register expects an AgentCard")
        existing = self._cards.get(card.agent_id)
        if existing is not None and existing != card:
            raise ValueError("agent card conflict; refusing overwrite")
        if existing is None and len(self._cards) >= _MAX_AGENTS:
            raise ValueError("agent directory limit reached")
        self._cards[card.agent_id] = card

    def get(self, agent_id: str) -> AgentCard | None:
        return self._cards.get(agent_id) \
            if isinstance(agent_id, str) else None

    def discover(self, *, query: str = "", capability: str | None = None,
                 limit: int = 20) -> list[AgentCard]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an int in 1..100")
        terms = _tokens(query) if isinstance(query, str) else None
        if terms is None:
            raise ValueError("query must be text")
        scored = []
        for seq, card in enumerate(self._cards.values()):
            if capability is not None and \
                    capability not in card.capabilities:
                continue
            haystack = _tokens(card.description + " " + card.label + " "
                               + " ".join(card.capabilities))
            if terms and not all(t in haystack for t in terms):
                continue
            score = sum(haystack.count(t) for t in terms)
            scored.append((-score, seq, card))
        scored.sort(key=lambda x: (x[0], x[1]))
        return [card for _, _, card in scored[:limit]]

    def export_json(self) -> str:
        return json.dumps(
            {"version": 1, "kind": "aurix-agent-directory",
             "cards": [c.to_dict() for c in self._cards.values()]},
            ensure_ascii=False, separators=(",", ":"))

    def import_json(self, raw: str) -> int:
        """Atomic import; conflict/credential cards import nothing."""
        if not isinstance(raw, str) or len(raw) > 200000:
            raise ValueError("directory must be text <= 200000 chars")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("directory is not valid JSON") from exc
        if not isinstance(data, dict) or set(data) != {
                "version", "kind", "cards"} or data["version"] != 1 \
                or data["kind"] != "aurix-agent-directory" \
                or not isinstance(data["cards"], list):
            raise ValueError("invalid directory shape")
        staged = AgentDirectory()
        staged._cards = dict(self._cards)
        before = len(staged)
        for item in data["cards"]:
            staged.register(AgentCard.from_dict(item))
        self._cards = staged._cards
        return len(self._cards) - before

    def publish_to_index(self, index: Any) -> int:
        """Publish cards as local content (agents inside the surface)."""
        added = 0
        for card in self._cards.values():
            if index.get("agents", card.agent_id) is not None:
                continue
            index.register(
                "agents", card.agent_id,
                title=f"Agente {card.agent_id} ({card.label})",
                body=(f"{card.description} Capacidades: "
                      f"{', '.join(card.capabilities)}. "
                      f"Transporte: {card.endpoint_kind}."),
                links=[])
            added += 1
        return added


class LocalAgentNode:
    """A local peer answering structured messages via a handler.

    The handler is operator-supplied code (a local model, another
    Aurix, a fixture). An exact replay returns the cached reply
    without re-running the handler (retry after a transport failure
    is safe); the same id with different content, and wrong
    recipient/scope, are refused. Handler failures are not cached.
    Result text is sanitized as untrusted data. Cache is bounded
    (oldest evicted), so exactly-once holds only within the window.
    """

    _DEDUP_CAP = 1024

    def __init__(self, card: AgentCard,
                 handler: Callable[[AgentMessage], dict[str, Any]],
                 *, allowed_scopes: set[str] | None = None) -> None:
        self.card = card
        self.handler = handler
        self.allowed_scopes = ({"consult", "discover"}
                               if allowed_scopes is None
                               else set(allowed_scopes))
        self._seen: OrderedDict[tuple[str, str],
                                tuple[str, AgentMessage]] = OrderedDict()

    def handle(self, message: AgentMessage) -> AgentMessage:
        if not isinstance(message, AgentMessage):
            raise ValueError("expected an AgentMessage")
        if message.recipient != self.card.agent_id:
            raise PermissionError("message addressed to another agent")
        if message.scope not in self.allowed_scopes:
            raise PermissionError("scope not accepted by this agent")
        if message.kind not in ("hello", "task", "ping"):
            raise ValueError("a result/error needs no reply")
        key = (message.sender, message.message_id)
        fingerprint = json.dumps(message.to_dict(), sort_keys=True,
                                 ensure_ascii=False)
        if key in self._seen:
            cached_fp, cached = self._seen[key]
            if cached_fp != fingerprint:
                raise ValueError(
                    "message_id reused with different content")
            self._seen.move_to_end(key)
            return AgentMessage.from_dict(
                json.loads(json.dumps(cached.to_dict())))
        payload = self.handler(message)
        if not isinstance(payload, dict):
            raise ValueError("agent handler must return a JSON object")
        flagged = 0
        clean: dict[str, Any] = {}
        for key2, value in payload.items():
            if isinstance(value, str):
                sanitized = sanitize_page_content(value)
                clean[key2] = sanitized["content"]
                flagged += len(sanitized["flagged"])
            else:
                clean[key2] = value
        reply = AgentMessage(
            message_id=f"{message.message_id[:57]}-reply",
            sender=self.card.agent_id, recipient=message.sender,
            kind="result", scope=message.scope, payload=clean,
            correlation_id=message.message_id,
            flagged_instructions=flagged)
        self._seen[key] = (fingerprint, reply)  # only on success
        while len(self._seen) > self._DEDUP_CAP:
            self._seen.popitem(last=False)
        return reply


class AgentClient:
    """Aurix side: exchanges only inside user-authorized scopes.

    No per-message permission prompt is needed inside an authorized
    scope (the user's standing decision); outside it, or for a
    remote card whose terms were not acknowledged, or offline with
    a remote card, the exchange is refused before any transport.
    Transports are explicitly configured callables only -- this
    client never discovers endpoints, logs in, or scrapes a chat UI.
    """

    def __init__(self, sender: str, directory: AgentDirectory, *,
                 authorized_scopes: set[str],
                 transports: dict[str, Callable[[AgentMessage],
                                                 AgentMessage]]) -> None:
        if not isinstance(sender, str) or not _ID_RE.fullmatch(sender):
            raise ValueError("invalid sender")
        self.sender = sender
        self.directory = directory
        self.authorized_scopes = set(authorized_scopes)
        self.transports = dict(transports)
        self._counter = 0

    def _exchange(self, agent_id: str, kind: str, scope: str,
                  payload: dict[str, Any],
                  message_id: str | None) -> AgentMessage:
        if scope not in self.authorized_scopes:
            raise PermissionError(
                "scope not authorized by the user; not sending")
        card = self.directory.get(agent_id)
        if card is None:
            raise ValueError("unknown agent; register it explicitly first")
        if card.endpoint_kind != "local":
            if not card.terms_acknowledged:
                raise PermissionError(
                    "remote agent terms not acknowledged; not sending")
            if offline_enabled():
                raise PermissionError(
                    "offline mode: remote agents are never contacted")
        transport = self.transports.get(agent_id)
        if transport is None:
            raise PermissionError(
                "no explicitly configured transport for this agent")
        self._counter += 1
        message = AgentMessage(
            message_id=message_id or f"msg-{self._counter}",
            sender=self.sender, recipient=agent_id, kind=kind,
            scope=scope, payload=payload)  # privacy check pre-transport
        reply = transport(message)
        if not isinstance(reply, AgentMessage) or \
                reply.kind != "result" or \
                reply.sender != agent_id or \
                reply.recipient != self.sender or \
                reply.correlation_id != message.message_id:
            raise ValueError("uncorrelated or malformed agent reply")
        return reply

    def hello(self, agent_id: str) -> AgentMessage:
        return self._exchange(agent_id, "hello", "discover", {}, None)

    def task(self, agent_id: str, task: Any, *,
             message_id: str | None = None,
             scope: str = "consult") -> AgentMessage:
        payload = task if isinstance(task, dict) else {"task": task}
        if not isinstance(payload, dict) or not payload:
            raise ValueError("task must be text or a non-empty object")
        return self._exchange(agent_id, "task", scope, payload, message_id)
