"""Fixture compartilhada dos ciclos host/ACL/cerebro/sessao.

Somente dados sinteticos locais: sem credencial, dado privado,
radio, servico, aparelho, download ou API paga.
"""
import pathlib
import socket
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from aurix.acl import DTNNode, FixtureProvenanceVerifier, SecurityBoundary, make_bundle
from aurix.agent_protocol import AgentCard, AgentDirectory, LocalAgentNode
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger
from aurix.host import AurixHost
from aurix.offline_brain import Arm, OfflineBrain, SemanticCache
from aurix.session import AurixSession

FIX = FixtureProvenanceVerifier({"fonte": b"fixture-host-cycles"})
EXTERNAL = []


def block_sockets():
    def blocked(*args, **kwargs):
        EXTERNAL.append(1)
        raise AssertionError("external socket attempted")
    socket.socket = blocked


def _transport(calls, handler=None):
    card = AgentCard(agent_id="agente-0", label="local",
                     capabilities=["resumo"], description="Resume")
    def handle(message):
        calls.append(message.message_id)
        if handler is not None:
            return handler(message)
        return {"resposta": "ok"}
    return card, LocalAgentNode(card, handle).handle


def make_host(name="no-a", calls=None, arm_fn=None, boundary=None,
              transport_handler=None,
              acl_capacity=None, pending_capacity=None,
              cache_capacity=None, audit_capacity=None):
    calls = [] if calls is None else calls
    card, transport = _transport(calls, transport_handler)
    directory = AgentDirectory()
    directory.register(card)
    ledger = DelegationLedger(user_scopes={"consult", "operate"})
    ledger.issue_root("root", holder="aurix",
                      scopes={"consult", "operate"}, budget=1000,
                      expires_at=100000)
    ledger.issue_root("revogavel", holder="aurix", scopes={"consult"},
                      budget=100, expires_at=100000)
    index = ContentIndex()
    session_kwargs = {}
    if audit_capacity is not None:
        session_kwargs["audit_capacity"] = audit_capacity
    session = AurixSession(directory=directory, ledger=ledger,
                           index=index,
                           transports={"agente-0": transport},
                           **session_kwargs)
    acl_kwargs = {}
    if acl_capacity is not None:
        acl_kwargs["capacity"] = acl_capacity
    acl = DTNNode(name, boundary or SecurityBoundary(FIX),
                  index=index, **acl_kwargs)
    arm = Arm("busca", "online",
              arm_fn or (lambda q: f"<p>{q} resposta</p>"))
    brain_kwargs = {}
    if pending_capacity is not None:
        brain_kwargs["pending_capacity"] = pending_capacity
    if cache_capacity is not None:
        brain_kwargs["cache"] = SemanticCache(capacity=cache_capacity)
    brain = OfflineBrain(index=index, arms=[arm], online=False,
                         **brain_kwargs)
    host_kwargs = {}
    if audit_capacity is not None:
        host_kwargs["audit_capacity"] = audit_capacity
    host = AurixHost(session=session, acl=acl, brain=brain,
                     **host_kwargs)
    return host, arm


def restore_host(state, calls=None, arm_fn=None, boundary=None, now=2000,
                 transport_handler=None,
                 audit_capacity=None):
    calls = [] if calls is None else calls
    _, transport = _transport(calls, transport_handler)
    arm = Arm("busca", "online",
              arm_fn or (lambda q: f"<p>{q} resposta</p>"))
    kwargs = {}
    if audit_capacity is not None:
        kwargs["audit_capacity"] = audit_capacity
    host = AurixHost.restore_state(
        state, boundary=boundary or SecurityBoundary(FIX), now=now,
        transports={"agente-0": transport}, arms=[arm], **kwargs)
    return host, arm


def bundle(i, destination, *, prefix="b", now=1000, ttl=86400,
           forged=False):
    item = make_bundle(
        bundle_id=f"{prefix}-{i}", source="fonte",
        destination=destination,
        payload={"source": "fonte", "id": f"{prefix}d-{i}",
                 "title": f"Doc {prefix} {i}",
                 "body": f"{prefix}tema{i} {prefix}alfa{i} conteudo",
                 "links": []},
        now=now, ttl_seconds=ttl, attest=FIX.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def finish(out, thresholds, filename, note):
    import json
    out["thresholds"] = thresholds
    out["external_attempts"] = len(EXTERNAL)
    out["external_max"] = out["external_attempts"]
    out["passed"] = all(
        out[key] <= value if key.endswith(("_max", "_attempts"))
        else out[key] >= value if key.endswith("_min")
        else out[key] == value
        for key, value in thresholds.items()
        if key != "fixed_before_running")
    out["date"] = "2026-12-14"
    out["note"] = note
    target = pathlib.Path(__file__).with_name(filename)
    target.write_text(json.dumps(out, indent=2, ensure_ascii=False)
                      + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    assert out["passed"]
