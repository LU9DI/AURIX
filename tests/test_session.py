"""Integrated session: protocol+mobile+offline+surface under grants."""
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

import pytest

from aurix.agent_protocol import AgentCard, AgentDirectory, LocalAgentNode
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger
from aurix.mobile import MobileAction, MobileSession, SimulatedDevice
from aurix.session import AurixSession


def make():
    directory = AgentDirectory()
    card = AgentCard(agent_id="agente-0", label="local",
                     capabilities=["resumo"], description="Resume textos")
    directory.register(card)
    node = LocalAgentNode(card, lambda m: {"resposta": "ok"})
    ledger = DelegationLedger(user_scopes={"consult", "operate"})
    ledger.issue_root("root", holder="aurix",
                      scopes={"consult", "operate"}, budget=100,
                      expires_at=100)
    device = SimulatedDevice("android", ["app-0"])
    mobile = MobileSession(device, permissions={"accessibility"},
                           authorized_apps={"app-0"},
                           authorized_scopes={"operate"})
    session = AurixSession(directory=directory, ledger=ledger,
                           index=ContentIndex(),
                           transports={"agente-0": node.handle},
                           mobile=mobile)
    return session, ledger, device


def test_discover_consult_offline_flush():
    session, ledger, _ = make()
    assert session.discover_open("resumo")["agent_id"] == "agente-0"
    reply = session.consult("agente-0", "oi", grant_id="root", now=1)
    assert reply["status"] == "ok" and ledger.remaining("root") == 99
    queued = session.consult("agente-0", "depois", grant_id="root",
                             now=1, online=False)
    assert queued["status"] == "queued" and ledger.remaining("root") == 99
    assert session.flush(now=2, online=False)["retained"] == 1
    assert session.flush(now=2) == {"sent": 1, "dropped": 0,
                                    "retained": 0}
    assert ledger.remaining("root") == 98


def test_privacy_and_scope_refused_pre_transport():
    session, _, _ = make()
    with pytest.raises(ValueError):
        session.consult("agente-0", {"api_key": "x"}, grant_id="root",
                        now=1)
    with pytest.raises(PermissionError):
        session.consult("agente-0", "x", grant_id="root", now=1,
                        scope="discover")


def test_mobile_plan_revocation_and_restart():
    session, ledger, device = make()
    plan = [MobileAction("tap", "app-0", target=f"i{i}")
            for i in range(5)]
    def revoke(index, action):
        if index == 2:
            ledger.revoke("root")
    result = session.run_mobile_plan(plan, grant_id="root", now=1,
                                     before_step=revoke)
    assert result["completed"] == 2 and device.executed == 2
    assert ledger.remaining("root") == 98
    state = session.snapshot_state()
    assert state["version"] == 3 and "checksum" in state
    # Restart without an external ledger: revocation/spent survive.
    restored = AurixSession.restore_state(state, transports={})
    assert restored.discover_open("resumo")["agent_id"] == "agente-0"
    assert restored.ledger.is_revoked("root")
    assert restored.ledger.remaining("root") == 98
    # An explicit ledger is the host's live authority and wins.
    ledger2 = DelegationLedger(user_scopes={"consult", "operate"})
    ledger2.issue_root("root", holder="aurix",
                       scopes={"consult", "operate"}, budget=100,
                       expires_at=100)
    assert AurixSession.restore_state(
        state, ledger=ledger2, transports={}).ledger is ledger2
    with pytest.raises(ValueError):  # tampered counter: checksum
        AurixSession.restore_state({**state, "counter": 999},
                                   transports={})
    # v2/v1 snapshots still restore (empty idempotency registry).
    v2 = {k: state[k] for k in ("kind", "directory", "index_frames",
                                "outbox", "ledger", "counter")}
    v2["version"] = 2
    assert AurixSession.restore_state(v2, transports={}) is not None
    v1 = {k: v2[k] for k in ("kind", "directory", "index_frames",
                             "outbox")}
    v1["version"] = 1
    with pytest.raises(ValueError):
        AurixSession.restore_state(v1, transports={})
    assert AurixSession.restore_state(
        v1, ledger=ledger2, transports={}) is not None


def test_idempotent_consult_plan_and_restart():
    session, ledger, device = make()
    r = session.consult("agente-0", "oi", grant_id="root", now=1,
                        message_id="m-1")
    d = session.consult("agente-0", "oi", grant_id="root", now=2,
                        message_id="m-1")
    assert d["duplicate"] and d["payload"] == r["payload"]
    assert ledger.remaining("root") == 99  # spent once
    with pytest.raises(ValueError):  # same id, different content
        session.consult("agente-0", "outro", grant_id="root", now=2,
                        message_id="m-1")
    q = session.consult("agente-0", "depois", grant_id="root", now=2,
                        online=False, message_id="m-2")
    q2 = session.consult("agente-0", "depois", grant_id="root", now=2,
                         online=False, message_id="m-2")
    assert q["status"] == q2["status"] == "queued"
    assert len(session.outbox) == 1
    assert session.flush(now=3)["sent"] == 1
    d2 = session.consult("agente-0", "depois", grant_id="root", now=4,
                         message_id="m-2")
    assert d2["status"] == "ok" and d2["duplicate"]
    assert ledger.remaining("root") == 98
    plan = [MobileAction("tap", "app-0", target=f"i{i}")
            for i in range(3)]
    p1 = session.run_mobile_plan(plan, grant_id="root", now=5,
                                 plan_id="plano-1")
    p2 = session.run_mobile_plan(plan, grant_id="root", now=6,
                                 plan_id="plano-1")
    assert p1["completed"] == p2["completed"] == 3 and p2["duplicate"]
    assert device.executed == 3 and ledger.remaining("root") == 95
    with pytest.raises(ValueError):
        session.run_mobile_plan(plan[:2], grant_id="root", now=6,
                                plan_id="plano-1")
    # Registry survives restart: replay still does not re-execute.
    restored = AurixSession.restore_state(session.snapshot_state(),
                                          transports={})
    d3 = restored.consult("agente-0", "oi", grant_id="root", now=7,
                          message_id="m-1")
    assert d3["duplicate"] and restored.ledger.remaining("root") == 95
