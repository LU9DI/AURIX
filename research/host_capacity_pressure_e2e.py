"""Gate pre-registrado ANTES de implementar (2026-12-14):
pressao de capacidade host/ACL/cerebro.

Falha esperada: store cheio de 'verificada' (forjado/sem pin)
bloqueia bundle confiavel, e store cheio de 'aplicada' bloqueia
tombstone/supersessao legitimos -- conteudo revogado fica no
cerebro por falta de vaga. Desenho fixado antes: sob pressao,
confiavel despeja SOMENTE a 'verificada' mais antiga (contado,
nunca confiavel/aplicada/revogada alheia); tombstone/supersessao
que de fato substitui/revoga aplicada da mesma chave+fonte+
destino compativel+created_at maior entra purgando o registro
antigo da propria chave (guarda tombstone/nova aplicada barra
replay). Forjado/verificada nunca despeja; downgrade/igual nao
entra nem muta; custodia confiavel cheia recusa explicito.
Capacidade nunca excedida; restore mantem cerebro/guarda.
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import copy

from host_cycle_fixture import (block_sockets, bundle, finish,
                                make_host, restore_host)
from aurix.acl import make_bundle
from host_cycle_fixture import FIX

block_sockets()
TH = {"flood_verificada": 10, "trusted_after_flood": 10,
      "brain_after_flood": 10, "verificada_left_max": 0,
      "evicted_counted": 10, "forged_over_cap_rejected": 10,
      "brain_intact_after_forged": 10,
      "full_applied": 10, "tomb_under_pressure": 10,
      "brain_revoked_max": 0, "tomb_kept": 10,
      "replay_after_pressure_max": 0,
      "supersede_under_pressure": 10, "brain_new": 10,
      "old_purged": 10, "downgrade_replay_max": 0,
      "brain_new_intact": 10,
      "downgrade_tomb_rejected": 10, "brain_downgrade_intact": 10,
      "custody_full_rejected": 1, "custody_kept": 10,
      "peer_revoked_under_pressure": 1, "peer_brain_max": 0,
      "restore_brain_new": 10, "arm_restored_max": 0,
      "capacity_exceeded_max": 0, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def doc(i, version, created, destination="*"):
    return make_bundle(
        bundle_id=f"{version}-{i}", source="fonte",
        destination=destination,
        payload={"source": "fonte", "id": f"doc-{i}",
                 "title": f"Doc {i}",
                 "body": f"{version}tema{i} {version}alfa{i} texto",
                 "links": []},
        now=created, attest=FIX.attest)


def tomb(i, tag, created):
    return make_bundle(
        bundle_id=f"{tag}-{i}", source="fonte", destination="*",
        payload={"source": "fonte", "id": f"doc-{i}", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=created, attest=FIX.attest)


def brain_ok(host, version, now):
    return sum(host.ask(f"{version}tema{i} {version}alfa{i}",
                        now=now)["status"] == "ok" for i in range(10))


def main():
    out = {"gate": "host_capacity_pressure"}
    over = 0
    # Flood nao confiavel nao bloqueia confiavel.
    host, _ = make_host(acl_capacity=10)
    for i in range(10):
        host.receive_bundle(bundle(i, "*", prefix="forj",
                                   forged=True), now=1000)
    out["flood_verificada"] = host.acl.counts()["verificada"]
    out["trusted_after_flood"] = sum(
        host.receive_bundle(doc(i, "v1", 1100), now=1100)["state"]
        == "aplicada" for i in range(10))
    out["brain_after_flood"] = brain_ok(host, "v1", 1100)
    out["verificada_left_max"] = host.acl.counts()["verificada"]
    out["evicted_counted"] = host.acl.evicted_total
    out["forged_over_cap_rejected"] = sum(
        host.receive_bundle(bundle(i, "*", prefix="forx",
                                   forged=True), now=1200)["state"]
        == "rejeitada" for i in range(10))
    out["brain_intact_after_forged"] = brain_ok(host, "v1", 1200)
    over = max(over, sum(host.acl.counts().values()) - 10)
    # Tombstone sob pressao: aplicada cheia nao protege revogado.
    out["full_applied"] = host.acl.counts()["aplicada"]
    out["tomb_under_pressure"] = sum(
        host.receive_bundle(tomb(i, "t1", 2000), now=2000)["state"]
        == "revogada" for i in range(10))
    out["brain_revoked_max"] = brain_ok(host, "v1", 2000)
    out["tomb_kept"] = host.acl.counts()["revogada"]
    out["replay_after_pressure_max"] = sum(
        host.receive_bundle(doc(i, "vr", 1100), now=2100)["state"]
        == "aplicada" for i in range(10))
    over = max(over, sum(host.acl.counts().values()) - 10)
    # Supersessao sob pressao + replay downgrade barrado.
    host2, _ = make_host(name="no-b", acl_capacity=10)
    for i in range(10):
        host2.receive_bundle(doc(i, "v1", 1000), now=1000)
    out["supersede_under_pressure"] = sum(
        host2.receive_bundle(doc(i, "v2", 2000), now=2000)["state"]
        == "aplicada" for i in range(10))
    out["brain_new"] = brain_ok(host2, "v2", 2000)
    out["old_purged"] = sum(host2.acl.state_of(f"v1-{i}") is None
                            for i in range(10))
    out["downgrade_replay_max"] = sum(
        host2.receive_bundle(doc(i, "v1", 1000), now=2100)["state"]
        == "aplicada" for i in range(10))
    out["brain_new_intact"] = brain_ok(host2, "v2", 2100)
    over = max(over, sum(host2.acl.counts().values()) - 10)
    # Downgrade tombstone sob pressao: recusa sem mutar.
    host3, _ = make_host(name="no-c", acl_capacity=10)
    for i in range(10):
        host3.receive_bundle(doc(i, "v1", 2000), now=2000)
    out["downgrade_tomb_rejected"] = sum(
        host3.receive_bundle(tomb(i, "td", 1000), now=2100)["state"]
        == "rejeitada" for i in range(10))
    out["brain_downgrade_intact"] = brain_ok(host3, "v1", 2100)
    # Custodia confiavel cheia: nada despejado, recusa explicita.
    host4, _ = make_host(name="no-d", acl_capacity=10)
    for i in range(10):
        host4.receive_bundle(doc(i, "v1", 1000, destination="no-z"),
                             now=1000)
    result = host4.receive_bundle(doc(0, "v9", 2000), now=2000)
    out["custody_full_rejected"] = int(
        result["state"] == "rejeitada"
        and result["reason"] == "capacidade")
    out["custody_kept"] = host4.acl.counts()["confiavel"]
    # Contato: par inundado recebe tombstone e revoga.
    src, _ = make_host(name="no-e", acl_capacity=10)
    src.receive_bundle(doc(0, "v1", 1000), now=1000)
    src.receive_bundle(tomb(0, "tc", 2000), now=2000)
    peer, _ = make_host(name="no-f", acl_capacity=10)
    peer.receive_bundle(doc(0, "v1", 1000), now=1000)
    for i in range(9):
        peer.receive_bundle(bundle(i, "*", prefix="forj",
                                   forged=True), now=1100)
    src.contact(peer, now=3000)
    out["peer_revoked_under_pressure"] = int(
        peer.acl.state_of("tc-0") == "revogada")
    out["peer_brain_max"] = int(
        peer.ask("v1tema0 v1alfa0", now=3000)["status"] == "ok")
    # Restore apos supersessao sob pressao.
    restored, arm2 = restore_host(
        copy.deepcopy(host2.snapshot_state()), now=2100)
    out["restore_brain_new"] = brain_ok(restored, "v2", 2200)
    out["arm_restored_max"] = arm2.activations
    out["capacity_exceeded_max"] = max(over, 0)
    audit = str(host.audit) + str(host2.audit)
    out["audit_payload_max"] = int("v1tema" in audit
                                   or "v2tema" in audit)
    finish(out, TH, "results-host-capacity-pressure-2026-12-14.json",
           "pressao capacidade: confiavel despeja verificada, "
           "tombstone/supersessao purgam propria chave; fixtures")


if __name__ == "__main__":
    main()
