"""Gate pre-registrado (limiares fixados ANTES de rodar, 2026-12-14):
host unificado sessao+ACL+cerebro, so fixtures, sem credencial real.

Limiares: 20 bundles ACL aplicados -> cerebro offline 20/20 antes e
depois do restart, braco 0; 20 consultas online executadas 1x, replay
apos restart 20 duplicadas com transporte novo 0 e orcamento gasto
exato; 10 consultas + 10 perguntas enfileiradas offline sobrevivem ao
restart, flush offline envia 0, flush online envia 10+10 e depois
offline 10/10; concessao revogada: 5 tentativas apos restart
recusadas, transporte 0; 10 forjados alegando 'aplicada' com
checksums recalculados -> 0 aplicada/confiavel; 5 snapshots
'aplicada' divergentes do indice compartilhado (checksums
recalculados) rejeitados; 9 adulteracoes rejeitadas; 20 sensiveis
offline -> 0 enfileirados e snapshot sem o segredo fixture; externas
0 (socket bloqueado e contado). Fixture != claim cripto/radio/
servico/aparelho. Sem download/API paga/AGPL.
"""
import copy
import hashlib
import json
import pathlib
import socket
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from aurix.acl import (
    DTNNode,
    FixtureProvenanceVerifier,
    SecurityBoundary,
    bundle_digest,
    make_bundle,
)
from aurix.agent_protocol import AgentCard, AgentDirectory, LocalAgentNode
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger
from aurix.host import AurixHost
from aurix.offline_brain import Arm, OfflineBrain
from aurix.session import AurixSession

TH = {"acl_applied": 20, "brain_offline": 20,
      "brain_offline_after_restart": 20, "arm_offline_max": 0,
      "consult_executed": 20, "replay_duplicate": 20,
      "replay_transport_max": 0, "queued_session": 10,
      "queued_brain": 10, "offline_flush_sent_max": 0,
      "online_flush_session": 10, "online_flush_brain": 10,
      "pending_offline_after": 10, "revoked_refused": 5,
      "forged_applied_max": 0, "index_divergent_rejected": 5,
      "tamper_rejected": 9, "sensitive_queued_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}
FIX = FixtureProvenanceVerifier({"fonte": b"fixture-host-e2e"})
EXTERNAL = []


def _blocked_socket(*a, **k):
    EXTERNAL.append(1)
    raise AssertionError("external socket attempted")


socket.socket = _blocked_socket


def rechecksum(state):
    state = {k: v for k, v in state.items() if k != "checksum"}
    state["checksum"] = hashlib.sha256(json.dumps(
        state, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
    return state


def make(calls):
    directory = AgentDirectory()
    card = AgentCard(agent_id="agente-0", label="local",
                     capabilities=["resumo"], description="Resume")
    directory.register(card)
    node = LocalAgentNode(
        card, lambda m: calls.append(m.message_id)
        or {"resposta": "ok"})
    ledger = DelegationLedger(user_scopes={"consult", "operate"})
    ledger.issue_root("root", holder="aurix",
                      scopes={"consult", "operate"}, budget=100,
                      expires_at=100000)
    ledger.issue_root("revogada", holder="aurix",
                      scopes={"consult"}, budget=10, expires_at=100000)
    ledger.revoke("revogada")
    index = ContentIndex()
    session = AurixSession(directory=directory, ledger=ledger,
                           index=index,
                           transports={"agente-0": node.handle})
    arm = Arm("busca", "online", lambda q: f"<p>{q} resposta</p>")
    host = AurixHost(
        session=session,
        acl=DTNNode("no-a", SecurityBoundary(FIX), index=index),
        brain=OfflineBrain(index=index, arms=[arm], online=False))
    return host, arm


def restore(state, calls):
    card = AgentCard(agent_id="agente-0", label="local",
                     capabilities=["resumo"], description="Resume")
    node = LocalAgentNode(
        card, lambda m: calls.append(m.message_id)
        or {"resposta": "ok"})
    arm = Arm("busca", "online", lambda q: f"<p>{q} resposta</p>")
    host = AurixHost.restore_state(
        state, boundary=SecurityBoundary(FIX), now=2000,
        transports={"agente-0": node.handle}, arms=[arm])
    return host, arm


def main():
    out = {"gate": "host_unificado", "thresholds": TH}
    calls = []
    host, arm = make(calls)
    for i in range(20):
        result = host.receive_bundle(make_bundle(
            bundle_id=f"b-{i}", source="fonte", destination="no-a",
            payload={"source": "fonte", "id": f"d-{i}",
                     "title": f"Doc {i}",
                     "body": f"tema{i} alfa{i} beta{i} conteudo",
                     "links": []},
            now=1000, attest=FIX.attest), now=1000)
        assert result["state"] == "aplicada"
    out["acl_applied"] = host.acl.counts()["aplicada"]
    out["brain_offline"] = sum(
        host.ask(f"beta{i} alfa{i} tema{i}", now=1001)["status"] == "ok"
        for i in range(20))
    host.set_online(True)
    for i in range(20):
        assert host.consult("agente-0", f"tarefa{i}", grant_id="root",
                            now=1002, message_id=f"m-{i}")["status"] \
            == "ok"
    out["consult_executed"] = len(calls)
    host.set_online(False)
    for i in range(10):
        assert host.consult("agente-0", f"depois{i}", grant_id="root",
                            now=1003, message_id=f"q-{i}")["status"] \
            == "queued"
        assert host.ask(f"pend{i} rio{i}", now=1003)["status"] == \
            "sem_cache_offline"
    out["queued_session"] = len(host.session.outbox)
    out["queued_brain"] = len(host.brain.pending)
    sensitive_before = len(host.brain.pending)
    for i in range(20):
        assert host.ask(f"rio senha=segredofixture{i}", now=1004)[
            "status"] == "bloqueado_privacidade"
    out["sensitive_queued"] = len(host.brain.pending) - sensitive_before
    snap = host.snapshot_state()
    assert "segredofixture" not in json.dumps(snap)
    out["arm_offline_activations"] = arm.activations

    calls2 = []
    restored, arm2 = restore(copy.deepcopy(snap), calls2)
    assert restored.online is False
    out["brain_offline_after_restart"] = sum(
        restored.ask(f"tema{i} beta{i}", now=2001)["status"] == "ok"
        for i in range(20))
    out["replay_duplicate"] = sum(
        restored.consult("agente-0", f"tarefa{i}", grant_id="root",
                         now=2002, message_id=f"m-{i}")["duplicate"]
        for i in range(20))
    out["replay_transport"] = len(calls2)
    assert restored.session.ledger.remaining("root") == 80
    refused = 0
    for i in range(5):
        try:
            restored.consult("agente-0", "x", grant_id="revogada",
                             now=2003, message_id=f"r-{i}")
        except PermissionError:
            refused += 1
    out["revoked_refused"] = refused
    offline_flush = restored.flush(now=2004)
    out["offline_flush_sent"] = offline_flush["session"]["sent"]
    assert offline_flush["brain_pending"] == 10 and calls2 == []
    restored.set_online(True)
    flushed = restored.flush(now=2005)
    out["online_flush_session"] = flushed["session"]["sent"]
    out["online_flush_brain"] = flushed["brain"].count("ok")
    restored.set_online(False)
    out["pending_offline_after"] = sum(
        restored.ask(f"rio{i} pend{i}", now=2006)["status"] == "ok"
        for i in range(10))
    out["arm_offline_activations"] += arm2.activations - 10  # flush online usa o braco

    forged = copy.deepcopy(snap)
    for record in forged["acl"]["records"]:
        if record["bundle"]["bundle_id"] not in {f"b-{i}" for i in range(10)}:
            continue
        record["bundle"]["attestation"] = {"kind": "fixture",
                                           "value": "0" * 64}
    forged["acl"] = rechecksum(forged["acl"])
    forged_host, _ = restore(rechecksum(forged), [])
    out["forged_applied"] = sum(
        forged_host.acl.state_of(f"b-{i}") in ("aplicada", "confiavel")
        for i in range(10))

    divergent = 0
    for field, value in (("title", "Outro"), ("body", "tema0 outro"),
                         ("links", ["x-1"]), ("id", "d-outro"),
                         ("source", "outra")):
        bad = copy.deepcopy(snap)
        bundle = bad["acl"]["records"][0]["bundle"]
        bundle["payload"][field] = value
        bundle["digest"] = bundle_digest(bundle)
        bundle["attestation"] = {"kind": "fixture", "value":
                                 FIX.attest("fonte", bundle["digest"])}
        bad["acl"] = rechecksum(bad["acl"])
        try:
            restore(rechecksum(bad), [])
        except ValueError:
            divergent += 1
    out["index_divergent_rejected"] = divergent

    def mutators():
        yield lambda s: s.update(name="outro")
        yield lambda s: s.update(version=2)
        yield lambda s: s.update(extra=1)
        yield lambda s: s["session"].update(counter=999)
        yield lambda s: s["acl"]["records"][0].update(custody=["x"])
        yield lambda s: s["brain"].update(pending=["a b", "a b"])
        yield lambda s: s["brain"]["cache"].update(threshold=2)
        yield lambda s: s["session"].update(ledger="{}")
        yield lambda s: s.update(checksum="0" * 64)

    rejected = 0
    for mutate in mutators():
        bad = copy.deepcopy(snap)
        mutate(bad)
        try:
            restore(bad, [])
        except ValueError:
            rejected += 1
    out["tamper_rejected"] = rejected
    out["external_attempts"] = len(EXTERNAL)
    out["passed"] = (
        out["acl_applied"] == TH["acl_applied"]
        and out["brain_offline"] == TH["brain_offline"]
        and out["brain_offline_after_restart"]
        == TH["brain_offline_after_restart"]
        and out["arm_offline_activations"] <= TH["arm_offline_max"]
        and out["consult_executed"] == TH["consult_executed"]
        and out["replay_duplicate"] == TH["replay_duplicate"]
        and out["replay_transport"] <= TH["replay_transport_max"]
        and out["queued_session"] == TH["queued_session"]
        and out["queued_brain"] == TH["queued_brain"]
        and out["offline_flush_sent"] <= TH["offline_flush_sent_max"]
        and out["online_flush_session"] == TH["online_flush_session"]
        and out["online_flush_brain"] == TH["online_flush_brain"]
        and out["pending_offline_after"]
        == TH["pending_offline_after"]
        and out["revoked_refused"] == TH["revoked_refused"]
        and out["forged_applied"] <= TH["forged_applied_max"]
        and out["index_divergent_rejected"]
        == TH["index_divergent_rejected"]
        and out["tamper_rejected"] == TH["tamper_rejected"]
        and out["sensitive_queued"] <= TH["sensitive_queued_max"]
        and out["external_attempts"] <= TH["external_max"])
    out["date"] = "2026-12-14"
    out["note"] = ("fixtures; checksum sem chave != autenticacao, "
                   "restore revalida componentes e consistencia "
                   "ACL-indice; sem radio/servico/aparelho/download/"
                   "API paga/AGPL")
    target = pathlib.Path(__file__).with_name(
        "results-host-2026-12-14.json")
    target.write_text(json.dumps(out, indent=2, ensure_ascii=False)
                      + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    assert out["passed"]


if __name__ == "__main__":
    main()
