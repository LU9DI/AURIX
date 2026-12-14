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
