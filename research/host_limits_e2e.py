"""Gate pre-registrado ANTES de implementar (2026-12-14): limites
vivos host/ACL/cerebro/sessao alinhados aos limites de restore.

Capacidades fixture pequenas (defaults = tetos de restore atuais:
ACL/cache 10000, pending 1000, auditoria 10000). Limiares: ACL cap20
aplica 20, proximos 10 validos + 10 forjados rejeitados por
capacidade sem armazenar/aplicar, duplicados 20 seguem aplicada;
pending cap10 enfileira 10, proximas 10 fila_cheia, duplicada segue
enfileirada, 10 sensiveis bloqueadas 0 enfileiradas; cache cap10
aprende 10 online, flush de 5 pendentes -> 5 cache_cheio retidas;
auditoria host/sessao <=25 com descartes contados; snapshot nos
tetos restaura: cerebro offline 20/20, pending 10, ACL aplicada 20,
braco offline 0; externas 0. Sem eviccao silenciosa, sem
credencial/privado/download/API paga/AGPL; fixture != servico.
"""
import copy
import json

from host_cycle_fixture import (block_sockets, bundle, finish,
                                make_host, restore_host)

block_sockets()
TH = {"acl_applied_at_cap": 20, "acl_over_cap_refused": 20,
      "acl_over_cap_stored_max": 0, "acl_duplicate_applied": 20,
      "pending_at_cap": 10, "pending_over_cap_refused": 10,
      "pending_duplicate_kept": 1, "sensitive_queued_max": 0,
      "cache_learned_at_cap": 10, "cache_full_flush": 5,
      "cache_full_retained": 5, "host_audit_max": 25,
      "session_audit_max": 25, "audit_dropped_min": 1,
      "brain_offline_after_restore": 20,
      "pending_after_restore": 10, "acl_applied_after_restore": 20,
      "arm_offline_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def main():
    out = {"gate": "host_limits_live_restore"}
    host, arm = make_host(acl_capacity=20, pending_capacity=10,
                          cache_capacity=10, audit_capacity=25)
    for i in range(20):
        assert host.receive_bundle(bundle(i, "no-a"),
                                   now=1000)["state"] == "aplicada"
    refused = 0
    for i in range(20, 30):
        result = host.receive_bundle(bundle(i, "no-a"), now=1001)
        refused += result["state"] == "rejeitada" \
            and result["reason"] == "capacidade"
    for i in range(10):
        result = host.receive_bundle(
            bundle(i, "no-a", prefix="forj", forged=True), now=1001)
        refused += result["state"] == "rejeitada" \
            and result["reason"] == "capacidade"
    out["acl_applied_at_cap"] = host.acl.counts()["aplicada"]
    out["acl_over_cap_refused"] = refused
    out["acl_over_cap_stored_max"] = sum(
        host.acl.state_of(bid) is not None
        for bid in [f"b-{i}" for i in range(20, 30)]
        + [f"forj-{i}" for i in range(10)])
    out["acl_duplicate_applied"] = sum(
        host.receive_bundle(bundle(i, "no-a"), now=1002)["state"]
        == "aplicada" for i in range(20))
    for i in range(10):
        assert host.ask(f"pend{i} rio{i}", now=1003)["status"] \
            == "sem_cache_offline"
    out["pending_over_cap_refused"] = sum(
        host.ask(f"extra{i} rio{i}", now=1004)["status"] == "fila_cheia"
        for i in range(10))
    out["pending_duplicate_kept"] = int(
        host.ask("pend0 rio0", now=1005)["status"]
        == "sem_cache_offline" and len(host.brain.pending) == 10)
    before = len(host.brain.pending)
    for i in range(10):
        assert host.ask(f"rio senha=segredofixture{i}",
                        now=1006)["status"] == "bloqueado_privacidade"
    out["sensitive_queued_max"] = len(host.brain.pending) - before
    out["pending_at_cap"] = len(host.brain.pending)
    snap = host.snapshot_state()
    assert "segredofixture" not in json.dumps(snap)
    restored, arm2 = restore_host(copy.deepcopy(snap), now=2000,
                                  audit_capacity=25)
    out["acl_applied_after_restore"] = restored.acl.counts()["aplicada"]
    out["pending_after_restore"] = len(restored.brain.pending)
    out["brain_offline_after_restore"] = sum(
        restored.ask(f"btema{i} balfa{i}", now=2001)["status"] == "ok"
        for i in range(20))
    out["arm_offline_max"] = arm.activations + arm2.activations
    out["host_audit_max"] = len(host.audit)
    out["session_audit_max"] = len(host.session.audit)
    out["audit_dropped_min"] = min(host.audit_dropped,
                                   host.session.audit_dropped)

    # Cache cheio: flush nao perde pendente nem finge sucesso.
    host2, _ = make_host("no-b", pending_capacity=10,
                         cache_capacity=10)
    for i in range(5):
        assert host2.ask(f"espera{i} lago{i}", now=1000)["status"] \
            == "sem_cache_offline"
    host2.set_online(True)
    for i in range(10):
        assert host2.ask(f"aprende{i} monte{i}",
                         now=1001)["status"] == "ok"
    out["cache_learned_at_cap"] = len(host2.brain.cache)
    flushed = host2.flush(now=1002)
    out["cache_full_flush"] = flushed["brain"].count("cache_cheio")
    out["cache_full_retained"] = len(host2.brain.pending)
    finish(out, TH, "results-host-limits-2026-12-14.json",
           "fixtures; teto vivo = teto restore, recusa explicita sem "
           "eviccao silenciosa; sem servico/credencial/download/"
           "API paga/AGPL")


if __name__ == "__main__":
    main()
