"""Host unificado: sessao+ACL+cerebro, restart atomico offline."""
import copy
import hashlib
import json
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

import pytest

from aurix.acl import DTNNode, FixtureProvenanceVerifier, SecurityBoundary, make_bundle
from aurix.agent_protocol import AgentCard, AgentDirectory, LocalAgentNode
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger
from aurix.host import AurixHost
from aurix.offline_brain import Arm, OfflineBrain
from aurix.session import AurixSession

FIX = FixtureProvenanceVerifier({"fonte": b"fixture-host"})


def make():
    directory = AgentDirectory()
    card = AgentCard(agent_id="agente-0", label="local",
                     capabilities=["resumo"], description="Resume")
    directory.register(card)
    calls = []
    node = LocalAgentNode(
        card, lambda m: calls.append(m.message_id) or {"resposta": "ok"})
    ledger = DelegationLedger(user_scopes={"consult", "operate"})
    ledger.issue_root("root", holder="aurix",
                      scopes={"consult", "operate"}, budget=100,
                      expires_at=100000)
    index = ContentIndex()
    session = AurixSession(directory=directory, ledger=ledger,
                           index=index,
                           transports={"agente-0": node.handle})
    acl = DTNNode("no-a", SecurityBoundary(FIX), index=index)
    arm = Arm("busca", "online", lambda q: f"<p>{q} resposta</p>")
    brain = OfflineBrain(index=index, arms=[arm], online=False)
    return AurixHost(session=session, acl=acl, brain=brain), calls, arm


def bundle(i=0):
    return make_bundle(
        bundle_id=f"b-{i}", source="fonte", destination="no-a",
        payload={"source": "fonte", "id": f"d-{i}", "title": f"Doc {i}",
                 "body": f"tema{i} alfa{i} beta{i} conteudo",
                 "links": []},
        now=1000, attest=FIX.attest)


def rechecksum(state):
    state = {k: v for k, v in state.items() if k != "checksum"}
    state["checksum"] = hashlib.sha256(json.dumps(
        state, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
    return state


def restore(state, calls):
    directory_card = AgentCard(agent_id="agente-0", label="local",
                               capabilities=["resumo"],
                               description="Resume")
    node = LocalAgentNode(
        directory_card,
        lambda m: calls.append(m.message_id) or {"resposta": "ok"})
    arm = Arm("busca", "online", lambda q: f"<p>{q} resposta</p>")
    host = AurixHost.restore_state(
        state, boundary=SecurityBoundary(FIX), now=1100,
        transports={"agente-0": node.handle}, arms=[arm])
    return host, arm


def test_shared_index_enforced():
    host, _, _ = make()
    with pytest.raises(ValueError):
        AurixHost(session=host.session, acl=host.acl,
                  brain=OfflineBrain(index=ContentIndex()))
    sink_node = DTNNode("no-a", SecurityBoundary(FIX),
                        sink=lambda p: True)
    with pytest.raises(ValueError):
        AurixHost(session=host.session, acl=sink_node, brain=host.brain)


def test_acl_to_brain_offline_and_restart_no_replay():
    host, calls, arm = make()
    assert host.receive_bundle(bundle(), now=1000)["state"] == "aplicada"
    assert host.ask("beta0 alfa0 tema0", now=1001)["status"] == "ok"
    assert arm.activations == 0 and calls == []
    host.set_online(True)
    reply = host.consult("agente-0", "oi", grant_id="root", now=1002,
                         message_id="m-1")
    host.set_online(False)
    assert host.consult("agente-0", "depois", grant_id="root",
                        now=1003, message_id="m-2")["status"] == "queued"
    assert host.ask("rio pendente", now=1003)["status"] == \
        "sem_cache_offline"
    assert host.ask("rio senha=fixture0", now=1003)["status"] == \
        "bloqueado_privacidade"
    snap = host.snapshot_state()
    assert "fixture0" not in json.dumps(snap)
    calls2 = []
    restored, arm2 = restore(copy.deepcopy(snap), calls2)
    assert restored.online is False and arm2.activations == 0
    assert restored.acl.state_of("b-0") == "aplicada"
    assert restored.ask("tema0 beta0", now=1101)["status"] == "ok"
    dup = restored.consult("agente-0", "oi", grant_id="root", now=1102,
                           message_id="m-1")
    assert dup["duplicate"] and dup["payload"] == reply["payload"]
    assert calls2 == []  # replay nao reexecuta
    offline_flush = restored.flush(now=1103)
    assert offline_flush["session"]["sent"] == 0
    assert offline_flush["brain_pending"] == 1 and calls2 == []
    restored.set_online(True)
    flushed = restored.flush(now=1104)
    assert flushed["session"]["sent"] == 1
    assert flushed["brain"] == ["ok"] and len(calls2) == 1
    restored.set_online(False)
    assert restored.ask("pendente rio", now=1105)["status"] == "ok"


def test_restore_forged_downgrades_and_tamper_rejected():
    host, _, _ = make()
    host.receive_bundle(bundle(), now=1000)
    snap = host.snapshot_state()
    forged = copy.deepcopy(snap)
    forged["acl"]["records"][0]["bundle"]["attestation"] = {
        "kind": "fixture", "value": "0" * 64}
    forged["acl"] = rechecksum(forged["acl"])
    restored, _ = restore(rechecksum(forged), [])
    assert restored.acl.state_of("b-0") == "verificada"
    for mutate in (
            lambda s: s.update(name="outro"),
            lambda s: s["session"].update(counter=999),
            lambda s: s["acl"]["records"][0].update(custody=["outro"]),
            lambda s: s["brain"].update(pending=["senha=x rio"]),
            lambda s: s.update(extra=1)):
        bad = copy.deepcopy(snap)
        mutate(bad)
        with pytest.raises(ValueError):
            restore(bad, [])
    # Pending sensivel mesmo com checksums recalculados: revalidado.
    bad = copy.deepcopy(snap)
    bad["brain"]["pending"] = ["senha=x rio"]
    bad["brain"] = rechecksum(bad["brain"])
    with pytest.raises(ValueError):
        restore(rechecksum(bad), [])
