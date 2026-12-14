"""Integrated Aurix session: protocol + mobile + offline + surface.

One object tying the fixture-proven pieces together under the
user's standing authority: agents are discovered in the local
directory, published into the offline ContentIndex and opened in
the EmbeddedSurface; consultations run only inside a delegation
grant (scope/budget/expiry/revocation checked before transport,
budget spent only on a correlated success) and queue in the
offline outbox when offline, revalidated at flush; mobile plans
run under an ``operate`` grant, rechecked at every step so a
mid-plan revocation stops execution. Session state (directory,
index, outbox) snapshots/restores atomically for a host restart.

Honest limits: local fixtures and explicitly configured transports
only. No real AI service, device, app or network is contacted, and
no interoperability is claimed. Remote cards still need terms
acknowledged and are refused offline (AgentClient rules); payloads
are public-only (credential/private fields refused pre-transport);
peer/screen content is untrusted data. Audit entries carry counts
and ids only, never payload or typed text.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Callable
from typing import Any

from aurix.agent_protocol import AgentClient, AgentDirectory, AgentMessage
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger, OfflineOutbox
from aurix.mobile import MobileAction, MobileSession
from aurix.offline import offline_enabled
from aurix.peerweb import EmbeddedSurface

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_HEX64_RE = re.compile(r"[0-9a-f]{64}")
_CAP = 10000


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()


def _copy(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False))


class AurixSession:
    """Discovery, consultation, mobile plans and offline queue."""

    def __init__(self, *, directory: AgentDirectory,
                 ledger: DelegationLedger, index: ContentIndex,
                 transports: dict[str, Callable[[AgentMessage],
                                                AgentMessage]],
                 mobile: MobileSession | None = None,
                 outbox: OfflineOutbox | None = None,
                 sender: str = "aurix", host: str | None = "aurix",
                 audit_capacity: int = _CAP):
        if type(audit_capacity) is not int \
                or not 1 <= audit_capacity <= _CAP:
            raise ValueError("audit_capacity must be an int in 1..10000")
        self.audit_capacity = audit_capacity
        self.audit_dropped = 0
        self.directory = directory
        self.ledger = ledger
        self.index = index
        self.transports = dict(transports)
        self.mobile = mobile
        self.outbox = outbox if outbox is not None else OfflineOutbox()
        self.sender = sender
        self.host = host
        self.audit: list[dict[str, Any]] = []
        self._counter = 0
        # Idempotency registry: exact replay returns the cached
        # outcome without transport/execution/spend; same id with
        # different content is refused. Bounded: new ids are
        # refused at capacity rather than evicting silently.
        self._seen: dict[str, dict[str, Any]] = {}
        self._plans: dict[str, dict[str, Any]] = {}
        self._client = AgentClient(
            sender, directory,
            authorized_scopes=set(ledger.user_scopes),
            transports=self.transports)

    def log_audit(self, entry: dict[str, Any]) -> None:
        """Anel limitado: descarta o mais antigo contando, nunca
        cresce sem teto nem finge auditoria completa."""
        if len(self.audit) >= self.audit_capacity:
            self.audit.pop(0)
            self.audit_dropped += 1
        self.audit.append(entry)

    # -- discovery / surface -------------------------------------------
    def surface(self) -> EmbeddedSurface:
        """Surface over the shared index (agents published first)."""
        self.directory.publish_to_index(self.index)
        if len(self.index) == 0:
            raise ValueError("nothing indexed yet; register content")
        return EmbeddedSurface.from_index(self.index, host=self.host)

    def discover_open(self, query: str, *,
                      capability: str | None = None) -> dict[str, Any]:
        """Find an agent by capability/query and open its card."""
        cards = self.directory.discover(query=query,
                                        capability=capability, limit=1)
        if not cards:
            raise ValueError("no agent matches; register it explicitly")
        card = cards[0]
        space = self.surface().open(f"agents--{card.agent_id}")
        self.log_audit({"kind": "discover", "agent": card.agent_id})
        return {"agent_id": card.agent_id, "label": card.label,
                "capabilities": list(card.capabilities),
                "url": space.url, "content": space.content}

    # -- consultation (protocol under delegation, offline-aware) -------
    def consult(self, agent_id: str, task: Any, *, grant_id: str,
                now: int, online: bool = True, scope: str = "consult",
                message_id: str | None = None) -> dict[str, Any]:
        """Consult inside the grant; queue instead of sending offline.

        Grant, privacy and (online) terms/offline rules are all
        checked before any transport runs; budget is spent only
        after a correlated reply, never while queued. An exact
        replay (same message_id, agent, scope, payload) returns the
        cached outcome with ``duplicate=True`` and spends nothing,
        even if the grant has since been revoked -- nothing runs.
        The same id with different content is refused. A transport
        failure records nothing, so the caller may retry the id.
        """
        payload = task if isinstance(task, dict) else {"task": task}
        if not isinstance(payload, dict) or not payload:
            raise ValueError("task must be text or a non-empty object")
        if message_id is None:
            self._counter += 1
            mid = f"ses-{self._counter}"
        else:
            mid = message_id
        fingerprint = _fingerprint({"agent": agent_id, "scope": scope,
                                    "payload": payload})
        seen = self._seen.get(mid) if isinstance(mid, str) else None
        if seen is not None:
            if seen["fingerprint"] != fingerprint:
                raise ValueError(
                    "message_id reused with different content")
            self.log_audit({"kind": "duplicate", "agent": agent_id,
                               "message_id": mid})
            return self._seen_result(mid, seen, duplicate=True)
        if len(self._seen) >= _CAP:
            raise ValueError("idempotency registry full; refusing new id")
        self.ledger.check(grant_id, scope=scope, amount=1, now=now)
        if not online:
            message = AgentMessage(  # privacy check pre-queue
                message_id=mid, sender=self.sender, recipient=agent_id,
                kind="task", scope=scope, payload=payload)
            if self.directory.get(agent_id) is None:
                raise ValueError("unknown agent; register it first")
            self.outbox.enqueue(message, grant_id=grant_id, now=now)
            self._seen[mid] = {"fingerprint": fingerprint,
                               "agent_id": agent_id, "status": "queued",
                               "payload": None, "flagged": 0}
            self.log_audit({"kind": "queued", "agent": agent_id,
                               "message_id": mid})
            return {"status": "queued", "message_id": mid,
                    "agent_id": agent_id, "duplicate": False}
        reply = self._client.task(agent_id, payload, message_id=mid,
                                  scope=scope)
        self.ledger.spend(grant_id, scope=scope, amount=1, now=now)
        self._seen[mid] = {"fingerprint": fingerprint,
                           "agent_id": agent_id, "status": "ok",
                           "payload": _copy(reply.payload),
                           "flagged": reply.flagged_instructions}
        self.log_audit({"kind": "consult", "agent": agent_id,
                           "message_id": mid,
                           "flagged": reply.flagged_instructions})
        return {"status": "ok", "message_id": mid,
                "correlation_id": reply.correlation_id,
                "agent_id": agent_id, "payload": reply.payload,
                "flagged_instructions": reply.flagged_instructions,
                "duplicate": False}

    @staticmethod
    def _seen_result(mid: str, seen: dict[str, Any], *,
                     duplicate: bool) -> dict[str, Any]:
        if seen["status"] == "queued":
            return {"status": "queued", "message_id": mid,
                    "agent_id": seen["agent_id"],
                    "duplicate": duplicate}
        return {"status": "ok", "message_id": mid,
                "correlation_id": mid, "agent_id": seen["agent_id"],
                "payload": _copy(seen["payload"]),
                "flagged_instructions": seen["flagged"],
                "duplicate": duplicate}

    def flush(self, *, now: int, online: bool = True) -> dict[str, int]:
        """Send queued tasks; grants/terms revalidated at send time.

        Sent tasks update the idempotency registry (later replay
        returns the result); dropped tasks leave it, so the id may
        be retried under a new grant.
        """
        def router(message: AgentMessage) -> AgentMessage:
            card = self.directory.get(message.recipient)
            if card is None:
                raise ValueError("unknown agent; retaining queued task")
            if card.endpoint_kind != "local":
                if not card.terms_acknowledged:
                    raise PermissionError("remote terms not acknowledged")
                if offline_enabled():
                    raise PermissionError("offline: remote never contacted")
            transport = self.transports.get(message.recipient)
            if transport is None:
                raise PermissionError("no configured transport")
            return transport(message)
        collect: list = []
        dropped: list = []
        result = self.outbox.flush(router, ledger=self.ledger, now=now,
                                   online=online, collect=collect,
                                   dropped_ids=dropped)
        for message, reply in collect:
            seen = self._seen.get(message.message_id)
            if seen is not None:
                seen.update(status="ok", payload=_copy(reply.payload),
                            flagged=reply.flagged_instructions)
        for mid in dropped:
            self._seen.pop(mid, None)
        self.log_audit({"kind": "flush", **result})
        return result

    # -- mobile plan under an operate grant ----------------------------
    def run_mobile_plan(self, actions: list[MobileAction], *,
                        grant_id: str, now: int,
                        confirmed: set[int] | None = None,
                        before_step: Any = None,
                        plan_id: str | None = None) -> dict[str, Any]:
        """Preflight all steps; grant rechecked per step; budget is
        spent only for steps that actually executed.

        With ``plan_id``, an exact replay returns the recorded
        result (``duplicate=True``) without executing or spending;
        the same id with different actions/confirmations is
        refused. A stopped plan is recorded as-is: resuming needs a
        new plan_id. Preflight refusals record nothing.
        """
        if self.mobile is None:
            raise ValueError("no mobile session configured")
        if not isinstance(actions, list) or not actions or \
                not all(isinstance(a, MobileAction) for a in actions):
            raise ValueError("plan must be a non-empty list")
        fingerprint = None
        if plan_id is not None:
            if not isinstance(plan_id, str) or \
                    not _ID_RE.fullmatch(plan_id):
                raise ValueError("invalid plan_id")
            fingerprint = _fingerprint({
                "actions": [{"kind": a.kind, "app": a.app,
                             "target": a.target, "text": a.text,
                             "sensitive": a.sensitive}
                            for a in actions],
                "confirmed": sorted(confirmed or set())})
            seen = self._plans.get(plan_id)
            if seen is not None:
                if seen["fingerprint"] != fingerprint:
                    raise ValueError(
                        "plan_id reused with different actions")
                self.log_audit({"kind": "duplicate_plan",
                                   "plan_id": plan_id})
                return {**seen["result"], "duplicate": True}
            if len(self._plans) >= _CAP:
                raise ValueError(
                    "plan registry full; refusing new plan_id")
        self.ledger.check(grant_id, scope="operate",
                          amount=len(actions), now=now)
        mobile = self.mobile
        had_scope = "operate" in mobile.authorized_scopes

        def hook(index: int, action: MobileAction) -> None:
            if before_step is not None:
                before_step(index, action)
            try:  # revocation/expiry mid-plan stops at this step
                self.ledger.check(grant_id, scope="operate",
                                  amount=1, now=now)
            except PermissionError:
                mobile.authorized_scopes.discard("operate")

        def spent(index: int, action: MobileAction) -> None:
            self.ledger.spend(grant_id, scope="operate",
                              amount=1, now=now)

        try:
            result = mobile.execute_plan(actions, confirmed=confirmed,
                                         before_step=hook,
                                         after_step=spent)
        finally:
            if had_scope:
                mobile.authorized_scopes.add("operate")
            else:
                mobile.authorized_scopes.discard("operate")
        result = {**result, "duplicate": False}
        if plan_id is not None:
            self._plans[plan_id] = {"fingerprint": fingerprint,
                                    "result": {k: result[k] for k in
                                               ("completed",
                                                "stopped_at",
                                                "reason")}}
        self.log_audit({"kind": "mobile_plan",
                           "completed": result["completed"],
                           "stopped_at": result["stopped_at"]})
        return result

    # -- restart: atomic snapshot/restore ------------------------------
    def snapshot_state(self) -> dict[str, Any]:
        """Directory+index+outbox+ledger+counter+idempotency (v3).

        Persisting the ledger means revocations/spent budget survive
        a host restart; persisting the idempotency registry means
        replays after restart still do not re-execute. The SHA-256
        checksum (no key) detects accidental corruption and naive
        tampering such as swapping in another valid ledger; it is
        not authentication against an attacker who recomputes it.
        """
        self.directory.publish_to_index(self.index)
        state = {"version": 3, "kind": "aurix-session",
                 "directory": self.directory.export_json(),
                 "index_frames": self.index.export_frames(),
                 "outbox": self.outbox.export_json(),
                 "ledger": self.ledger.export_json(),
                 "counter": self._counter,
                 "seen": [{"message_id": mid, **_copy(v)}
                          for mid, v in sorted(self._seen.items())],
                 "plans": [{"plan_id": pid,
                            "fingerprint": v["fingerprint"],
                            **v["result"]}
                           for pid, v in sorted(self._plans.items())],
                 "sender": self.sender, "host": self.host}
        state["checksum"] = _fingerprint(state)
        return state

    @classmethod
    def restore_state(cls, state: Any, *,
                      ledger: DelegationLedger | None = None,
                      transports: dict[str, Callable[[AgentMessage],
                                                     AgentMessage]],
                      mobile: MobileSession | None = None,
                      sender: str = "aurix",
                      host: str | None = "aurix",
                      audit_capacity: int = _CAP) -> AurixSession:
        """Build a fresh session or raise; nothing half-restored.

        v3 carries ledger + idempotency registry under a checksum
        (verified before anything is built); an explicitly passed
        ledger is the host's live authority and wins, while the
        embedded one is still validated. v2/v1 restore as before
        (empty registry; v1 needs an explicit ledger).
        """
        if not isinstance(state, dict) \
                or state.get("kind") != "aurix-session":
            raise ValueError("invalid session snapshot shape")
        seen: dict[str, dict[str, Any]] = {}
        plans: dict[str, dict[str, Any]] = {}
        if state.get("version") == 3:
            keys = {"version", "kind", "directory", "index_frames",
                    "outbox", "ledger", "counter", "seen", "plans",
                    "sender", "host", "checksum"}
            if set(state) != keys \
                    or type(state["counter"]) is not int \
                    or state["counter"] < 0 \
                    or not isinstance(state["checksum"], str) \
                    or not _HEX64_RE.fullmatch(state["checksum"]) \
                    or not hmac.compare_digest(
                        state["checksum"], _fingerprint(
                            {k: v for k, v in state.items()
                             if k != "checksum"})):
                raise ValueError("invalid or tampered session snapshot")
            restored_ledger = DelegationLedger.import_json(
                state["ledger"])
            if ledger is None:
                ledger = restored_ledger
            counter = state["counter"]
            if not isinstance(state["sender"], str) \
                    or not _ID_RE.fullmatch(state["sender"]) \
                    or not (state["host"] is None or
                            isinstance(state["host"], str)):
                raise ValueError("invalid session snapshot shape")
            sender, host = state["sender"], state["host"]
            seen = cls._restore_seen(state["seen"], sender)
            plans = cls._restore_plans(state["plans"])
        elif state.get("version") == 2:
            if set(state) != {"version", "kind", "directory",
                              "index_frames", "outbox", "ledger",
                              "counter"} \
                    or type(state["counter"]) is not int \
                    or state["counter"] < 0:
                raise ValueError("invalid session snapshot shape")
            restored_ledger = DelegationLedger.import_json(
                state["ledger"])  # validated even if host overrides
            if ledger is None:
                ledger = restored_ledger
            counter = state["counter"]
        elif state.get("version") == 1:
            if set(state) != {"version", "kind", "directory",
                              "index_frames", "outbox"} \
                    or ledger is None:
                raise ValueError(
                    "v1 snapshot needs an explicit ledger")
            counter = 0
        else:
            raise ValueError("invalid session snapshot shape")
        directory = AgentDirectory()
        directory.import_json(state["directory"])
        index = ContentIndex()
        index.import_frames(state["index_frames"])
        outbox = OfflineOutbox()
        outbox.import_json(state["outbox"], ledger=ledger)
        session = cls(directory=directory, ledger=ledger, index=index,
                      transports=transports, mobile=mobile,
                      outbox=outbox, sender=sender, host=host,
                      audit_capacity=audit_capacity)
        session._counter = counter
        session._seen = seen
        session._plans = plans
        return session

    @staticmethod
    def _restore_seen(raw: Any, sender: str) -> dict[str, dict[str, Any]]:
        if not isinstance(raw, list) or len(raw) > _CAP:
            raise ValueError("invalid idempotency registry")
        seen: dict[str, dict[str, Any]] = {}
        for item in raw:
            if not isinstance(item, dict) or set(item) != {
                    "message_id", "fingerprint", "agent_id", "status",
                    "payload", "flagged"} \
                    or not isinstance(item["message_id"], str) \
                    or not _ID_RE.fullmatch(item["message_id"]) \
                    or item["message_id"] in seen \
                    or not isinstance(item["fingerprint"], str) \
                    or not _HEX64_RE.fullmatch(item["fingerprint"]) \
                    or not isinstance(item["agent_id"], str) \
                    or not _ID_RE.fullmatch(item["agent_id"]) \
                    or item["status"] not in ("queued", "ok") \
                    or type(item["flagged"]) is not int \
                    or item["flagged"] < 0 \
                    or (item["status"] == "queued") != \
                    (item["payload"] is None):
                raise ValueError("invalid idempotency registry")
            if item["payload"] is not None:
                AgentMessage(  # public-only check on cached payload
                    message_id=item["message_id"], sender=sender,
                    recipient=item["agent_id"], kind="result",
                    scope="consult", payload=item["payload"])
            seen[item["message_id"]] = {
                k: _copy(item[k]) for k in
                ("fingerprint", "agent_id", "status", "payload",
                 "flagged")}
        return seen

    @staticmethod
    def _restore_plans(raw: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(raw, list) or len(raw) > _CAP:
            raise ValueError("invalid plan registry")
        plans: dict[str, dict[str, Any]] = {}
        for item in raw:
            if not isinstance(item, dict) or set(item) != {
                    "plan_id", "fingerprint", "completed",
                    "stopped_at", "reason"} \
                    or not isinstance(item["plan_id"], str) \
                    or not _ID_RE.fullmatch(item["plan_id"]) \
                    or item["plan_id"] in plans \
                    or not isinstance(item["fingerprint"], str) \
                    or not _HEX64_RE.fullmatch(item["fingerprint"]) \
                    or type(item["completed"]) is not int \
                    or not 0 <= item["completed"] <= 200 \
                    or not (item["stopped_at"] is None or
                            (type(item["stopped_at"]) is int and
                             0 <= item["stopped_at"] < 200)) \
                    or not isinstance(item["reason"], str) \
                    or len(item["reason"]) > 500:
                raise ValueError("invalid plan registry")
            plans[item["plan_id"]] = {
                "fingerprint": item["fingerprint"],
                "result": {k: item[k] for k in
                           ("completed", "stopped_at", "reason")}}
        return plans
