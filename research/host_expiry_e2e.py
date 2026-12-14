"""Gate pre-registrado ANTES de implementar (2026-12-14): expiracao/
poda explicita host/ACL/cerebro (manutencao controlada).

Falha confirmada: expire_sweep/maintenance ausentes -- bundle
verificada/confiavel vencido e doc de cache vencido ficam invisiveis
mas ocupam capacidade para sempre (recusa permanente apos o teto).
Limiares: ACL cap20 (5 aplicada + 5 confiavel custodia + 10
verificada, ttl100) e cache cap10 aprendido online em t=1000;
manutencao no limite exato (t=1100) poda 0; manutencao apos TTL do
cache (7d) expira 15, poda 15, mantem aplicada 5, poda cache 10;
2a manutencao idempotente 0; replay dos 15 podados = expirada,
0 armazenado, 0 resposta do cerebro, aplicada 5/5 offline; 15 novos
aplicam na capacidade liberada e 10 novos aprendem no cache;
now invalido (bool/-1/str/float) recusado sem mutacao; snapshot/
restore apos poda: aplicada 20, cerebro offline 20/20, pending 15,
braco restaurado 0; auditoria so contagens, sem payload; externas 0.
Aplicada NUNCA poda (dedup/consistencia com indice); pending sem
timestamp nao expira nesta manutencao. Sem eviccao silenciosa nem
automatica: so maintenance(now) explicita. Fixtures sem credencial/
download/API paga/AGPL; fixture != servico.
"""
import copy
import json

from host_cycle_fixture import (block_sockets, bundle, finish,
                                make_host, restore_host)

block_sockets()
TH = {"sweep_at_boundary_purged": 0, "acl_expired": 15,
      "acl_purged": 15, "acl_kept_aplicada": 5, "cache_purged": 10,
      "second_sweep_purged": 0, "replay_expired": 15,
      "replay_stored_max": 0, "replay_brain_ok_max": 0,
      "applied_brain_offline": 5, "new_applied_after_purge": 15,
      "new_cache_learned": 10, "invalid_now_refused": 4,
      "invalid_now_mutation_max": 0, "acl_applied_after_restore": 20,
      "brain_offline_after_restore": 20, "pending_after_restore": 15,
      "arm_restored_max": 0, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def main():
    out = {"gate": "host_expiry_maintenance"}
    host, arm = make_host(acl_capacity=20, cache_capacity=10)
    for i in range(5):
        assert host.receive_bundle(
            bundle(i, "no-a", prefix="apl", ttl=100),
            now=1000)["state"] == "aplicada"
        assert host.receive_bundle(
            bundle(i, "outro", prefix="cus", ttl=100),
            now=1000)["state"] == "confiavel"
    for i in range(10):
        assert host.receive_bundle(
            bundle(i, "no-a", prefix="ver", ttl=100, forged=True),
            now=1000)["state"] == "verificada"
    host.set_online(True)
    for i in range(10):
        assert host.ask(f"aprende{i} monte{i}",
                        now=1000)["status"] == "ok"
    host.set_online(False)
    assert len(host.brain.cache) == 10
    edge = host.maintenance(now=1100)  # == created+ttl: nao expirou
    out["sweep_at_boundary_purged"] = edge["acl_purged"] \
        + edge["cache_purged"]
    later = 1000 + 7 * 86400 + 1
    swept = host.maintenance(now=later)
    out["acl_expired"] = swept["acl_expired"]
    out["acl_purged"] = swept["acl_purged"]
    out["acl_kept_aplicada"] = swept["acl_kept_aplicada"]
    out["cache_purged"] = swept["cache_purged"]
    again = host.maintenance(now=later)
    out["second_sweep_purged"] = again["acl_purged"] \
        + again["cache_purged"]
    replay = [bundle(i, "outro", prefix="cus", ttl=100)
              for i in range(5)] + [
        bundle(i, "no-a", prefix="ver", ttl=100, forged=True)
        for i in range(10)]
    out["replay_expired"] = sum(
        host.receive_bundle(b, now=later)["state"] == "expirada"
        for b in replay)
    out["replay_stored_max"] = sum(
        host.acl.state_of(b["bundle_id"]) is not None for b in replay)
    out["replay_brain_ok_max"] = sum(
        host.ask(f"{p}tema{i} {p}alfa{i}", now=later)["status"] == "ok"
        for p, n in (("cus", 5), ("ver", 10)) for i in range(n))
    out["applied_brain_offline"] = sum(
        host.ask(f"apltema{i} aplalfa{i}", now=later)["status"] == "ok"
        for i in range(5))
    out["new_applied_after_purge"] = sum(
        host.receive_bundle(bundle(i, "no-a", prefix="novo",
                                   now=later), now=later)["state"]
        == "aplicada" for i in range(15))
    host.set_online(True)
    for i in range(10):
        assert host.ask(f"reaprende{i} vale{i}",
                        now=later)["status"] == "ok"
    host.set_online(False)
    out["new_cache_learned"] = len(host.brain.cache)
    before = (host.acl.counts(), len(host.brain.cache),
              len(host.brain.pending))
    refused = 0
    for bad in (True, -1, "agora", 1.5):
        try:
            host.maintenance(now=bad)
        except ValueError:
            refused += 1
    out["invalid_now_refused"] = refused
    out["invalid_now_mutation_max"] = int(
        before != (host.acl.counts(), len(host.brain.cache),
                   len(host.brain.pending)))
    out["audit_payload_max"] = int(
        "tema" in json.dumps(host.audit)
        or "monte" in json.dumps(host.audit))
    restored, arm2 = restore_host(
        copy.deepcopy(host.snapshot_state()), now=later + 10)
    out["acl_applied_after_restore"] = \
        restored.acl.counts()["aplicada"]
    out["pending_after_restore"] = len(restored.brain.pending)
    out["brain_offline_after_restore"] = sum(
        restored.ask(f"{p}tema{i} {p}alfa{i}",
                     now=later + 11)["status"] == "ok"
        for p, n in (("apl", 5), ("novo", 15)) for i in range(n))
    out["arm_restored_max"] = arm2.activations
    finish(out, TH, "results-host-expiry-2026-12-14.json",
           "fixtures; manutencao explicita, aplicada nunca poda, "
           "sem eviccao silenciosa/automatica; sem servico/"
           "credencial/download/API paga/AGPL")


if __name__ == "__main__":
    main()
