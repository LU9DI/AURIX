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

from collections.abc import Callable
from typing import Any

from aurix.agent_protocol import AgentClient, AgentDirectory, AgentMessage
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger, OfflineOutbox
from aurix.mobile import MobileAction, MobileSession
from aurix.offline import offline_enabled
from aurix.peerweb import EmbeddedSurface


class AurixSession:
    """Discovery, consultation, mobile plans and offline queue."""

    def __init__(self, *, directory: AgentDirectory,
                 ledger: DelegationLedger, index: ContentIndex,
                 transports: dict[str, Callable[[AgentMessage],
                                                AgentMessage]],
                 mobile: MobileSession | None = None,
                 outbox: OfflineOutbox | None = None,
                 sender: str = "aurix", host: str | None = "aurix"):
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
        self._client = AgentClient(
            sender, directory,
            authorized_scopes=set(ledger.user_scopes),
            transports=self.transports)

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
        self.audit.append({"kind": "discover", "agent": card.agent_id})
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
        after a correlated reply, never while queued.
        """
        self.ledger.check(grant_id, scope=scope, amount=1, now=now)
        payload = task if isinstance(task, dict) else {"task": task}
        if not isinstance(payload, dict) or not payload:
            raise ValueError("task must be text or a non-empty object")
        self._counter += 1
        mid = message_id or f"ses-{self._counter}"
        if not online:
            message = AgentMessage(  # privacy check pre-queue
                message_id=mid, sender=self.sender, recipient=agent_id,
                kind="task", scope=scope, payload=payload)
            if self.directory.get(agent_id) is None:
                raise ValueError("unknown agent; register it first")
            self.outbox.enqueue(message, grant_id=grant_id, now=now)
            self.audit.append({"kind": "queued", "agent": agent_id,
                               "message_id": mid})
            return {"status": "queued", "message_id": mid,
                    "agent_id": agent_id}
        reply = self._client.task(agent_id, payload, message_id=mid,
                                  scope=scope)
        self.ledger.spend(grant_id, scope=scope, amount=1, now=now)
        self.audit.append({"kind": "consult", "agent": agent_id,
                           "message_id": mid,
                           "flagged": reply.flagged_instructions})
        return {"status": "ok", "message_id": mid,
                "correlation_id": reply.correlation_id,
                "agent_id": agent_id, "payload": reply.payload,
                "flagged_instructions": reply.flagged_instructions}

    def flush(self, *, now: int, online: bool = True) -> dict[str, int]:
        """Send queued tasks; grants/terms revalidated at send time."""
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
        result = self.outbox.flush(router, ledger=self.ledger, now=now,
                                   online=online)
        self.audit.append({"kind": "flush", **result})
        return result

    # -- mobile plan under an operate grant ----------------------------
    def run_mobile_plan(self, actions: list[MobileAction], *,
                        grant_id: str, now: int,
                        confirmed: set[int] | None = None,
                        before_step: Any = None) -> dict[str, Any]:
        """Preflight all steps; grant rechecked per step; budget is
        spent only for steps that actually executed."""
        if self.mobile is None:
            raise ValueError("no mobile session configured")
        if not isinstance(actions, list) or not actions:
            raise ValueError("plan must be a non-empty list")
        self.ledger.check(grant_id, scope="operate",
                          amount=len(actions), now=now)
        mobile = self.mobile
        had_scope = "operate" in mobile.authorized_scopes

        def hook(index: int, action: MobileAction) -> None:
            if before_step is not None:
                before_step(index, action)
            try:  # revocation/expiry mid-plan stops at this step;
                # budget for a step is spent as it is cleared to run
                self.ledger.spend(grant_id, scope="operate",
                                  amount=1, now=now)
            except PermissionError:
                mobile.authorized_scopes.discard("operate")

        try:
            result = mobile.execute_plan(actions, confirmed=confirmed,
                                         before_step=hook)
        finally:
            if had_scope:
                mobile.authorized_scopes.add("operate")
        self.audit.append({"kind": "mobile_plan",
                           "completed": result["completed"],
                           "stopped_at": result["stopped_at"]})
        return result

    # -- restart: atomic snapshot/restore ------------------------------
    def snapshot_state(self) -> dict[str, Any]:
        """Directory + index + outbox + ledger + counter (v2).

        Persisting the ledger means revocations and spent budget
        survive a host restart instead of silently resetting.
        """
        self.directory.publish_to_index(self.index)
        return {"version": 2, "kind": "aurix-session",
                "directory": self.directory.export_json(),
                "index_frames": self.index.export_frames(),
                "outbox": self.outbox.export_json(),
                "ledger": self.ledger.export_json(),
                "counter": self._counter}

    @classmethod
    def restore_state(cls, state: Any, *,
                      ledger: DelegationLedger | None = None,
                      transports: dict[str, Callable[[AgentMessage],
                                                     AgentMessage]],
                      mobile: MobileSession | None = None,
                      sender: str = "aurix",
                      host: str | None = "aurix") -> AurixSession:
        """Build a fresh session or raise; nothing half-restored.

        v2 carries its ledger; an explicitly passed ledger is the
        host's live authority and wins (it may have moved on since
        the snapshot), while the embedded one is still validated.
        v1 snapshots restore only with an explicit ledger.
        """
        if not isinstance(state, dict) \
                or state.get("kind") != "aurix-session":
            raise ValueError("invalid session snapshot shape")
        if state.get("version") == 2:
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
                      outbox=outbox, sender=sender, host=host)
        session._counter = counter
        return session
