"""Attenuated delegation + offline outbox for agent exchanges.

User authority is the root: a root grant only carries scopes the
user authorized, and every delegation can only narrow -- subset of
scopes, no larger budget, no later expiry, bounded depth, no holder
repeated in the chain (no cycles). Revoking a grant revokes its
whole subtree; siblings are unaffected. Budget is spent only by an
explicit ``spend`` (or a successful outbox send), never widened.

The outbox queues public-only ``AgentMessage`` tasks while offline
and revalidates the grant at send time -- a grant revoked/expired
after enqueueing does not send. Nothing here contacts a service:
transports are explicitly configured callables, terms/scope checks
stay in ``AgentClient``/the operator, and payloads already refused
credentials/private fields at message construction. Fixture/local
model only; no interoperability with any real AI service claimed.
Logical ticks (ints) are used for expiry so fixtures are exact.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable

from aurix.agent_protocol import AgentMessage

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _check_id(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ValueError(f"invalid {name}")
    return value


def _check_scopes(scopes: Any) -> frozenset[str]:
    if not isinstance(scopes, (set, frozenset, list)) or not scopes or \
            not all(isinstance(s, str) and _ID_RE.fullmatch(s)
                    for s in scopes):
        raise ValueError("scopes must be a non-empty set of ids")
    return frozenset(scopes)


@dataclass(frozen=True)
class DelegationGrant:
    grant_id: str
    holder: str
    scopes: frozenset[str]
    budget: int
    expires_at: int
    parent_id: str | None
    depth: int


class DelegationLedger:
    """Grants rooted in user-authorized scopes; attenuation only."""

    def __init__(self, *, user_scopes: set[str],
                 max_depth: int = 4, capacity: int = 10000) -> None:
        if type(capacity) is not int or not 1 <= capacity <= 10000:
            raise ValueError("capacity must be an int in 1..10000")
        self.capacity = capacity
        self.user_scopes = _check_scopes(user_scopes)
        if type(max_depth) is not int or not 0 <= max_depth <= 16:
            raise ValueError("max_depth must be an int in 0..16")
        self.max_depth = max_depth
        self._grants: dict[str, DelegationGrant] = {}
        self._spent: dict[str, int] = {}
        self._revoked: set[str] = set()

    def get(self, grant_id: str) -> DelegationGrant | None:
        return self._grants.get(grant_id) \
            if isinstance(grant_id, str) else None

    def _add(self, grant: DelegationGrant) -> DelegationGrant:
        if grant.grant_id in self._grants:
            raise ValueError("duplicate grant_id; refusing overwrite")
        if len(self._grants) >= self.capacity:
            raise ValueError("ledger capacity reached")
        if type(grant.budget) is not int or grant.budget <= 0:
            raise ValueError("budget must be a positive int")
        if type(grant.expires_at) is not int or grant.expires_at < 0:
            raise ValueError("expires_at must be a non-negative tick")
        self._grants[grant.grant_id] = grant
        self._spent[grant.grant_id] = 0
        return grant

    def issue_root(self, grant_id: str, *, holder: str,
                   scopes: set[str], budget: int,
                   expires_at: int) -> DelegationGrant:
        scopes = _check_scopes(scopes)
        if not scopes <= self.user_scopes:
            raise PermissionError(
                "root grant exceeds user-authorized scopes")
        return self._add(DelegationGrant(
            _check_id(grant_id, "grant_id"), _check_id(holder, "holder"),
            scopes, budget, expires_at, None, 0))

    def _chain(self, grant: DelegationGrant) -> list[DelegationGrant]:
        chain = [grant]
        while chain[-1].parent_id is not None:
            chain.append(self._grants[chain[-1].parent_id])
        return chain

    def delegate(self, grant_id: str, *, parent_id: str, holder: str,
                 scopes: set[str], budget: int,
                 expires_at: int) -> DelegationGrant:
        parent = self.get(parent_id)
        if parent is None:
            raise ValueError("unknown parent grant")
        scopes = _check_scopes(scopes)
        holder = _check_id(holder, "holder")
        if parent.grant_id in self._revoked or \
                any(g.grant_id in self._revoked
                    for g in self._chain(parent)):
            raise PermissionError("parent grant is revoked")
        if not scopes <= parent.scopes:
            raise PermissionError("delegation cannot widen scopes")
        if type(budget) is not int or budget > parent.budget:
            raise PermissionError("delegation cannot widen budget")
        if type(expires_at) is not int or \
                expires_at > parent.expires_at:
            raise PermissionError("delegation cannot extend expiry")
        if parent.depth + 1 > self.max_depth:
            raise PermissionError("delegation depth limit reached")
        if holder in {g.holder for g in self._chain(parent)}:
            raise PermissionError("holder already in chain (cycle)")
        return self._add(DelegationGrant(
            _check_id(grant_id, "grant_id"), holder, scopes, budget,
            expires_at, parent.grant_id, parent.depth + 1))

    def revoke(self, grant_id: str) -> None:
        if self.get(grant_id) is None:
            raise ValueError("unknown grant")
        self._revoked.add(grant_id)  # cascades via ancestor check

    def is_revoked(self, grant_id: str) -> bool:
        grant = self.get(grant_id)
        return grant is None or any(
            g.grant_id in self._revoked for g in self._chain(grant))

    def remaining(self, grant_id: str) -> int:
        grant = self.get(grant_id)
        if grant is None:
            raise ValueError("unknown grant")
        return grant.budget - self._spent[grant_id]

    def check(self, grant_id: str, *, scope: str, amount: int,
              now: int) -> DelegationGrant:
        """Validate without spending (used at outbox send time)."""
        grant = self.get(grant_id)
        if grant is None:
            raise PermissionError("unknown grant")
        if self.is_revoked(grant_id):
            raise PermissionError("grant revoked")
        if type(now) is not int or now > grant.expires_at or any(
                now > g.expires_at for g in self._chain(grant)):
            raise PermissionError("grant expired")
        if scope not in grant.scopes:
            raise PermissionError("scope not in grant")
        if type(amount) is not int or amount <= 0 or \
                amount > self.remaining(grant_id):
            raise PermissionError("budget exceeded")
        return grant

    def spend(self, grant_id: str, *, scope: str, amount: int,
              now: int) -> None:
        self.check(grant_id, scope=scope, amount=amount, now=now)
        self._spent[grant_id] += amount

    def export_json(self) -> str:
        """Grants/spent/revoked for host restart; ids/scopes/counts."""
        return json.dumps(
            {"version": 1, "kind": "aurix-delegation-ledger",
             "user_scopes": sorted(self.user_scopes),
             "max_depth": self.max_depth, "capacity": self.capacity,
             "grants": [{"grant_id": g.grant_id, "holder": g.holder,
                         "scopes": sorted(g.scopes),
                         "budget": g.budget,
                         "expires_at": g.expires_at,
                         "parent_id": g.parent_id, "depth": g.depth,
                         "spent": self._spent[g.grant_id]}
                        for g in sorted(self._grants.values(),
                                        key=lambda g: (g.depth,
                                                       g.grant_id))],
             "revoked": sorted(self._revoked)},
            ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def import_json(cls, raw: str) -> DelegationLedger:
        """Rebuild atomically, re-running every attenuation rule.

        Tampering (widened scope/budget/expiry, bad parent/depth,
        spent outside 0..budget, unknown revoked, duplicates,
        extra fields) raises and restores nothing.
        """
        if not isinstance(raw, str) or len(raw) > 500000:
            raise ValueError("ledger must be text <= 500000 chars")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("ledger is not valid JSON") from exc
        if not isinstance(data, dict) or set(data) not in (
                {"version", "kind", "user_scopes", "max_depth",
                 "grants", "revoked"},
                {"version", "kind", "user_scopes", "max_depth",
                 "capacity", "grants", "revoked"}) \
                or data["version"] != 1 \
                or data["kind"] != "aurix-delegation-ledger" \
                or not isinstance(data["grants"], list) \
                or len(data["grants"]) > 10000 \
                or not isinstance(data["revoked"], list):
            raise ValueError("invalid ledger shape")
        ledger = cls(user_scopes=_check_scopes(data["user_scopes"]),
                     max_depth=data["max_depth"],
                     capacity=data.get("capacity", 10000))
        fields = {"grant_id", "holder", "scopes", "budget",
                  "expires_at", "parent_id", "depth", "spent"}
        staged = []
        for item in data["grants"]:
            if not isinstance(item, dict) or set(item) != fields \
                    or type(item["depth"]) is not int \
                    or type(item["spent"]) is not int \
                    or not 0 <= item["spent"] <= (
                        item["budget"]
                        if type(item["budget"]) is int else -1):
                raise ValueError("invalid grant in ledger")
            staged.append(item)
        for item in sorted(staged, key=lambda g: g["depth"]):
            scopes = _check_scopes(item["scopes"])
            if item["parent_id"] is None:
                if item["depth"] != 0:
                    raise ValueError("root grant depth must be 0")
                grant = ledger.issue_root(
                    item["grant_id"], holder=item["holder"],
                    scopes=set(scopes), budget=item["budget"],
                    expires_at=item["expires_at"])
            else:
                parent = ledger.get(item["parent_id"])
                if parent is None or item["depth"] != parent.depth + 1:
                    raise ValueError("grant parent/depth mismatch")
                grant = ledger.delegate(
                    item["grant_id"], parent_id=item["parent_id"],
                    holder=item["holder"], scopes=set(scopes),
                    budget=item["budget"],
                    expires_at=item["expires_at"])
            ledger._spent[grant.grant_id] = item["spent"]
        revoked = data["revoked"]
        if len(revoked) != len(set(revoked)) or not all(
                isinstance(g, str) and ledger.get(g) is not None
                for g in revoked):
            raise ValueError("revoked grants must be known, unique")
        ledger._revoked = set(revoked)
        return ledger


class OfflineOutbox:
    """FIFO queue of public tasks; revalidated when actually sent."""

    def __init__(self, *, capacity: int = 1000) -> None:
        if type(capacity) is not int or not 1 <= capacity <= 10000:
            raise ValueError("capacity must be an int in 1..10000")
        self.capacity = capacity
        self._queue: list[tuple[AgentMessage, str]] = []

    def __len__(self) -> int:
        return len(self._queue)

    def enqueue(self, message: AgentMessage, *, grant_id: str,
                now: int) -> None:
        if not isinstance(message, AgentMessage):
            raise ValueError("expected an AgentMessage")
        _check_id(grant_id, "grant_id")
        if message.kind != "task":
            raise ValueError("only tasks are queued")
        if any(m.message_id == message.message_id
               for m, _ in self._queue):
            raise ValueError("duplicate message_id in outbox")
        if len(self._queue) >= self.capacity:
            raise ValueError("outbox capacity reached")
        self._queue.append((message, grant_id))

    def flush(self, transport: Callable[[AgentMessage], AgentMessage],
              *, ledger: DelegationLedger, now: int,
              online: bool, collect: list | None = None,
              dropped_ids: list | None = None) -> dict[str, int]:
        if not online:
            return {"sent": 0, "dropped": 0,
                    "retained": len(self._queue)}
        sent = dropped = 0
        retained: list[tuple[AgentMessage, str]] = []
        for message, grant_id in self._queue:
            try:
                ledger.check(grant_id, scope=message.scope,
                             amount=1, now=now)
            except PermissionError:
                dropped += 1  # revoked/expired/over-budget: never sent
                if dropped_ids is not None:
                    dropped_ids.append(message.message_id)
                continue
            try:
                reply = transport(message)
            except Exception:
                retained.append((message, grant_id))
                continue
            if not isinstance(reply, AgentMessage) or \
                    reply.kind != "result" or \
                    reply.correlation_id != message.message_id or \
                    reply.sender != message.recipient or \
                    reply.recipient != message.sender:
                retained.append((message, grant_id))
                continue
            ledger.spend(grant_id, scope=message.scope, amount=1,
                         now=now)  # budget only on correlated success
            if collect is not None:
                collect.append((message, reply))
            sent += 1
        self._queue = retained
        return {"sent": sent, "dropped": dropped,
                "retained": len(retained)}

    def export_json(self) -> str:
        return json.dumps(
            {"version": 1, "kind": "aurix-offline-outbox",
             "items": [{"message": m.to_dict(), "grant_id": g}
                       for m, g in self._queue]},
            ensure_ascii=False, separators=(",", ":"))

    def import_json(self, raw: str, *,
                    ledger: DelegationLedger) -> int:
        """Atomic import; unknown grant/scope or dup imports nothing."""
        if not isinstance(raw, str) or len(raw) > 500000:
            raise ValueError("outbox must be text <= 500000 chars")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("outbox is not valid JSON") from exc
        if not isinstance(data, dict) or set(data) != {
                "version", "kind", "items"} or data["version"] != 1 \
                or data["kind"] != "aurix-offline-outbox" \
                or not isinstance(data["items"], list) \
                or len(data["items"]) > self.capacity:
            raise ValueError("invalid outbox shape")
        staged: list[tuple[AgentMessage, str]] = []
        seen = {m.message_id for m, _ in self._queue}
        for item in data["items"]:
            if not isinstance(item, dict) or set(item) != {
                    "message", "grant_id"}:
                raise ValueError("invalid outbox item")
            message = AgentMessage.from_dict(item["message"])
            grant = ledger.get(item["grant_id"]) \
                if isinstance(item["grant_id"], str) else None
            if grant is None or message.scope not in grant.scopes:
                raise PermissionError(
                    "queued task grant unknown or scope outside grant")
            if message.kind != "task" or message.message_id in seen:
                raise ValueError("duplicate or non-task in outbox")
            seen.add(message.message_id)
            staged.append((message, item["grant_id"]))
        if len(self._queue) + len(staged) > self.capacity:
            raise ValueError("outbox capacity reached")
        self._queue.extend(staged)
        return len(staged)


def publish_status(index: Any, *, ledger: DelegationLedger,
                   outbox: OfflineOutbox) -> int:
    """Status card for the surface: counts only, never payload text."""
    if index.get("system", "delegacao-fila") is not None:
        return 0
    grants = len(ledger._grants)
    revoked = len(ledger._revoked)
    index.register(
        "system", "delegacao-fila",
        title="Delegação e fila offline",
        body=(f"Delegação atenuada: {grants} concessões, "
              f"{revoked} revogadas. Fila offline: {len(outbox)} "
              "tarefas aguardando, revalidadas no envio."),
        links=[])
    return 1
