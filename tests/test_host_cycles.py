"""Ciclos host/ACL/cerebro/sessao: mesh, limites, flush com falha."""
import copy
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

import pytest

from aurix.acl import (DTNNode, FixtureProvenanceVerifier,
                       SecurityBoundary, make_bundle)
from aurix.agent_protocol import AgentCard, AgentDirectory, LocalAgentNode
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger
from aurix.host import AurixHost
from aurix.offline_brain import Arm, OfflineBrain, SemanticCache
from aurix.session import AurixSession

FIX = FixtureProvenanceVerifier({"fonte": b"fixture-host-cycles-test"})


def make(name="no-a", calls=None, arm_fn=None, boundary=None, **caps):
    calls = [] if calls is None else calls
    directory = AgentDirectory()
    card = AgentCard(agent_id="agente-0", label="local",
                     capabilities=["resumo"], description="Resume")
    directory.register(card)
    node = LocalAgentNode(
        card, lambda m: calls.append(m.message_id)
        or {"resposta": "ok"})
    ledger = DelegationLedger(user_scopes={"consult", "operate"})
    ledger.issue_root("root", holder="aurix",
                      scopes={"consult", "operate"}, budget=1000,
                      expires_at=100000)
    ledger.issue_root("revogavel", holder="aurix", scopes={"consult"},
                      budget=100, expires_at=100000)
    index = ContentIndex()
    session = AurixSession(
        directory=directory, ledger=ledger, index=index,
        transports={"agente-0": node.handle},
        **({"audit_capacity": caps["audit_capacity"]}
           if "audit_capacity" in caps else {}))
    acl = DTNNode(name, boundary or SecurityBoundary(FIX), index=index,
                  **({"capacity": caps["acl_capacity"]}
                     if "acl_capacity" in caps else {}))
    arm = Arm("busca", "online",
              arm_fn or (lambda q: f"<p>{q} resposta</p>"))
    brain = OfflineBrain(
        index=index, arms=[arm], online=False,
        **({"pending_capacity": caps["pending_capacity"]}
           if "pending_capacity" in caps else {}),
        **({"cache": SemanticCache(capacity=caps["cache_capacity"])}
           if "cache_capacity" in caps else {}))
    host = AurixHost(session=session, acl=acl, brain=brain,
                     **({"audit_capacity": caps["audit_capacity"]}
                        if "audit_capacity" in caps else {}))
    return host, arm


def restore(state, calls=None, arm_fn=None, boundary=None, now=2000,
            **caps):
    calls = [] if calls is None else calls
    card = AgentCard(agent_id="agente-0", label="local",
                     capabilities=["resumo"], description="Resume")
    node = LocalAgentNode(
        card, lambda m: calls.append(m.message_id)
        or {"resposta": "ok"})
    arm = Arm("busca", "online",
              arm_fn or (lambda q: f"<p>{q} resposta</p>"))
    host = AurixHost.restore_state(
        state, boundary=boundary or SecurityBoundary(FIX), now=now,
        transports={"agente-0": node.handle}, arms=[arm], **caps)
    return host, arm


def bundle(i, destination, prefix="b", forged=False):
    item = make_bundle(
        bundle_id=f"{prefix}-{i}", source="fonte",
        destination=destination,
        payload={"source": "fonte", "id": f"{prefix}d-{i}",
                 "title": f"Doc {prefix} {i}",
                 "body": f"{prefix}tema{i} {prefix}alfa{i} conteudo",
                 "links": []},
        now=1000, attest=FIX.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def test_mesh_restart_mid_route_and_local_queues_do_not_travel():
    hosts = {n: make(n)[0] for n in ("no-a", "no-b", "no-c", "no-d")}
    a, b, c, d = hosts.values()
    for i in range(5):
        a.receive_bundle(bundle(i, "no-d"), now=1000)
    d.consult("agente-0", "local", grant_id="root", now=1001,
              message_id="local-0")
    d.ask("pergunta local rio", now=1001)
    a.contact(b, now=1002)
    b, _ = restore(copy.deepcopy(b.snapshot_state()), now=1003)
    b.contact(c, now=1004)
    c, _ = restore(copy.deepcopy(c.snapshot_state()), now=1005)
    c.contact(d, now=1006)
    assert d.acl.counts()["aplicada"] == 5
    assert d.acl.custody_of("b-0") == ["no-a", "no-b", "no-c", "no-d"]
    assert all(h.session.index.get("fonte", "bd-0") is None
               for h in (a, b, c))
    assert d.ask("btema0 balfa0", now=1007)["status"] == "ok"
    assert AurixHost.mesh_round([a, b, c, d], now=1008) == {
        "contacts": 4, "sent": 0, "received": 0}
    assert all(len(h.session.outbox) == 0 and not h.brain.pending
               for h in (a, b, c))
    with pytest.raises(ValueError):
        a.contact(a, now=1009)
    with pytest.raises(ValueError):
        AurixHost.mesh_round([a, make("no-a")[0]], now=1009)


def test_promote_pending_explicit_after_pin_arrives():
    host, _ = make("no-e", boundary=SecurityBoundary(None))
    host.receive_bundle(bundle(0, "no-e", prefix="pin"), now=1000)
    host.receive_bundle(bundle(0, "no-e", prefix="pinf", forged=True),
                        now=1000)
    host, _ = restore(copy.deepcopy(host.snapshot_state()),
                      boundary=SecurityBoundary(None), now=1100)
    assert host.promote_pending(now=1101) == 0
    host.acl.boundary.verifier = FIX
    assert host.promote_pending(now=1102) == 1
    assert host.ask("pintema0 pinalfa0", now=1103)["status"] == "ok"
    assert host.acl.state_of("pinf-0") == "verificada"


def test_live_limits_refuse_explicitly_and_survive_restore():
    host, arm = make(acl_capacity=3, pending_capacity=2,
                     cache_capacity=2, audit_capacity=5)
    for i in range(3):
        assert host.receive_bundle(bundle(i, "no-a"),
                                   now=1000)["state"] == "aplicada"
    over = host.receive_bundle(bundle(3, "no-a"), now=1001)
    assert over == {"bundle_id": "b-3", "state": "rejeitada",
                    "reason": "capacidade", "duplicate": False}
    assert host.acl.state_of("b-3") is None
    assert host.receive_bundle(bundle(0, "no-a"),
                               now=1001)["state"] == "aplicada"
    assert host.ask("pend0 rio0", now=1002)["status"] == \
        "sem_cache_offline"
    assert host.ask("pend1 rio1", now=1002)["status"] == \
        "sem_cache_offline"
    assert host.ask("extra rio", now=1002)["status"] == "fila_cheia"
    assert len(host.audit) == len(host.session.audit) <= 5
    assert host.audit_dropped == host.session.audit_dropped > 0
    restored, _ = restore(copy.deepcopy(host.snapshot_state()),
                          now=2000, audit_capacity=5)
    assert restored.acl.capacity == 3
    assert restored.brain.pending_capacity == 2
    assert len(restored.brain.pending) == 2
    assert restored.receive_bundle(bundle(9, "no-a"),
                                   now=2001)["reason"] == "capacidade"
    assert arm.activations == 0


def test_cache_full_flush_retains_pending():
    host, _ = make("no-b", pending_capacity=2, cache_capacity=2)
    assert host.brain.cache.capacity == 2  # vazio nao perde o teto
    host.ask("espera0 lago0", now=1000)
    host.set_online(True)
    assert host.ask("aprende0 monte0", now=1001)["status"] == "ok"
    assert host.ask("aprende1 monte1", now=1001)["status"] == "ok"
    assert host.flush(now=1002)["brain"] == ["cache_cheio"]
    assert host.brain.pending == ["espera0 lago0"]


def test_storage_limits_ledger_outbound_mobile():
    from aurix.content_index import ContentIndex as CI
    from aurix.delegation import DelegationLedger as DL
    from aurix.mobile import MobileAction, MobileSession, SimulatedDevice
    ledger = DL(user_scopes={"consult"}, capacity=2)
    for i in range(2):
        ledger.issue_root(f"g{i}", holder="aurix", scopes={"consult"},
                          budget=10, expires_at=100000)
    with pytest.raises(ValueError):
        ledger.issue_root("g2", holder="aurix", scopes={"consult"},
                          budget=10, expires_at=100000)
    assert DL.import_json(ledger.export_json()).capacity == 2
    brain = OfflineBrain(index=CI(), online=True, outbound_capacity=2,
                         arms=[Arm("busca", "online",
                                   lambda q: f"<p>{q} resposta</p>")])
    for i in range(3):
        assert brain.ask(f"tema{i} rio{i}", now=1000)["status"] == "ok"
    assert len(brain.outbound) == 2 and brain.outbound_dropped == 1
    mobile = MobileSession(SimulatedDevice("android", ["app-a"]),
                           permissions={"accessibility"},
                           authorized_apps={"app-a"},
                           authorized_scopes={"operate"},
                           audit_capacity=2)
    for _ in range(3):
        mobile.execute(MobileAction(kind="open_app", app="app-a"))
    assert len(mobile.audit_log) == 2 and mobile.audit_dropped == 1
    for bad in (0, True, 10001):
        with pytest.raises(ValueError):
            DL(user_scopes={"consult"}, capacity=bad)
