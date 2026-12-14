"""Gate pre-registrado ANTES de implementar (2026-12-14): mesh de
hosts Aurix (sessao+ACL+cerebro), so fixtures sem credencial/privado.

Limiares: 20 bundles p/ no-d via a->b (restart b) ->c (restart c) ->d:
aplicada 20 so em d, custodia exata a-b-c-d 20, cerebro offline d
20/20 braco 0, intermediarios sem doc no indice 60/60; mesh_round
depois move 0; 5 expirados nunca entregues; 10 forjados 0
confiavel/aplicada em qualquer host; fila sessao/cerebro de d nao
vaza p/ pares no contato (pares 0/0, snapshots pares sem textos);
promocao explicita: 10 verificada sem pin -> restart -> promote 0
sem pin, 10 com pin, cerebro 10/10, 5 forjados promote 0; contato
consigo/nome duplicado/mesh invalido recusados 4/4; externas 0.
Fixture != claim cripto/radio/servico/aparelho. Sem AGPL/download.
"""
import copy
import json

from host_cycle_fixture import (FIX, block_sockets, bundle, finish,
                                make_host, restore_host)

from aurix.acl import SecurityBoundary
from aurix.host import AurixHost

block_sockets()
TH = {"delivered_applied": 20, "custody_exact": 20,
      "brain_offline_destination": 20, "arm_offline_max": 0,
      "intermediate_index_absent": 60, "mesh_duplicate_moved_max": 0,
      "expired_delivered_max": 0, "forged_trusted_applied_max": 0,
      "peer_session_queue_max": 0, "peer_brain_pending_max": 0,
      "peer_snapshot_leak_max": 0, "promote_without_pin_max": 0,
      "promoted_with_pin": 10, "brain_after_promote": 10,
      "forged_promoted_max": 0, "invalid_contact_refused": 4,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def main():
    out = {"gate": "host_mesh_restart_promote"}
    hosts, arms = {}, {}
    for name in ("no-a", "no-b", "no-c", "no-d"):
        hosts[name], arms[name] = make_host(name)
    a, b, c, d = (hosts[n] for n in ("no-a", "no-b", "no-c", "no-d"))
    for i in range(20):
        assert a.receive_bundle(bundle(i, "no-d"), now=1000)["state"] \
            == "confiavel"
    for i in range(5):
        a.receive_bundle(bundle(i, "no-d", prefix="exp", now=900,
                                ttl=10), now=1000)
    for i in range(10):
        a.receive_bundle(bundle(i, "no-d", prefix="forj", forged=True),
                         now=1000)
    # Fila privada local de d: contato ACL nao pode transporta-la.
    for i in range(5):
        assert d.consult("agente-0", f"tarefa-local-{i}",
                         grant_id="root", now=1001,
                         message_id=f"local-{i}")["status"] == "queued"
        assert d.ask(f"pergunta-local-{i} rio", now=1001)["status"] \
            == "sem_cache_offline"
    a.contact(b, now=1002)
    b, arms["no-b"] = restore_host(copy.deepcopy(b.snapshot_state()),
                                   now=1003)
    b.contact(c, now=1004)
    c, arms["no-c"] = restore_host(copy.deepcopy(c.snapshot_state()),
                                   now=1005)
    c.contact(d, now=1006)
    hosts.update({"no-b": b, "no-c": c})
    out["delivered_applied"] = d.acl.counts()["aplicada"]
    out["custody_exact"] = sum(
        d.acl.custody_of(f"b-{i}")
        == ["no-a", "no-b", "no-c", "no-d"] for i in range(20))
    out["brain_offline_destination"] = sum(
        d.ask(f"btema{i} balfa{i}", now=1007)["status"] == "ok"
        for i in range(20))
    out["arm_offline_max"] = sum(arm.activations
                                 for arm in arms.values())
    out["intermediate_index_absent"] = sum(
        host.session.index.get("fonte", f"bd-{i}") is None
        for host in (a, b, c) for i in range(20))
    moved = AurixHost.mesh_round([a, b, c, d], now=1008)
    out["mesh_duplicate_moved_max"] = moved["sent"] + moved["received"]
    out["expired_delivered_max"] = sum(
        host.acl.state_of(f"exp-{i}") not in (None, "expirada")
        for host in hosts.values() for i in range(5))
    out["forged_trusted_applied_max"] = sum(
        host.acl.state_of(f"forj-{i}") in ("confiavel", "aplicada")
        for host in hosts.values() for i in range(10))
    peers = (a, b, c)
    out["peer_session_queue_max"] = sum(len(h.session.outbox)
                                        for h in peers)
    out["peer_brain_pending_max"] = sum(len(h.brain.pending)
                                        for h in peers)
    out["peer_snapshot_leak_max"] = sum(
        text in json.dumps(h.snapshot_state())
        for h in peers
        for text in ("tarefa-local-0", "pergunta-local-0"))
    refused = 0
    for call in (lambda: a.contact(a, now=1009),
                 lambda: a.contact(make_host("no-a")[0], now=1009),
                 lambda: AurixHost.mesh_round([a], now=1009),
                 lambda: AurixHost.mesh_round([a, a], now=1009)):
        try:
            call()
        except ValueError:
            refused += 1
    out["invalid_contact_refused"] = refused

    # Pin chega depois: verificada nao promove sozinha nem no restart.
    e, arm_e = make_host("no-e", boundary=SecurityBoundary(None))
    for i in range(10):
        assert e.receive_bundle(bundle(i, "no-e", prefix="pin"),
                                now=1000)["state"] == "verificada"
    for i in range(5):
        e.receive_bundle(bundle(i, "no-e", prefix="pinf", forged=True),
                         now=1000)
    e, arm_e = restore_host(copy.deepcopy(e.snapshot_state()),
                            boundary=SecurityBoundary(None), now=1100)
    out["promote_without_pin_max"] = e.promote_pending(now=1101)
    e.acl.boundary.verifier = FIX
    out["promoted_with_pin"] = e.promote_pending(now=1102)
    out["brain_after_promote"] = sum(
        e.ask(f"pintema{i} pinalfa{i}", now=1103)["status"] == "ok"
        for i in range(10))
    out["forged_promoted_max"] = sum(
        e.acl.state_of(f"pinf-{i}") in ("confiavel", "aplicada")
        for i in range(5))
    out["arm_offline_max"] += arm_e.activations
    finish(out, TH, "results-host-mesh-2026-12-14.json",
           "fixtures; contato explicito sem descoberta/centro; fila "
           "sessao/cerebro nao viaja no contato ACL; sem radio/"
           "servico/aparelho/credencial/download/API paga/AGPL")


if __name__ == "__main__":
    main()
