"""Gate pre-registrado ANTES de implementar (2026-12-14):
atualizacao de conteudo aplicado via ACL (supersessao ordenada).

Falha confirmada: v2 confiavel do mesmo payload (source,id) com
corpo novo fica 'confiavel/sink_recusou_ou_duplicado' para sempre e
o cerebro offline segue respondendo o corpo velho -- aplicada
nunca poda e o indice recusa sobrescrita, logo conteudo aplicado
e imutavel/stale por construcao.
Limiares: 10 docs v1 (t=1000) aplicada, cerebro velho 10/10; v2
mesma chave, created_at maior (t=2000), mesma fonte, destino
compativel: aplicada 10, v1 rebaixa p/ confiavel/'substituida' 10,
cerebro novo 10/10 e velho 0; downgrade created_at menor e
conflito created_at igual com corpo diferente: aplicada 0/10 cada,
cerebro novo intacto 10/10; forjado mais novo: verificada 10, nao
supersede; outra fonte confiavel sobre a mesma chave: aplicada
0/10; entrada manual do indice (sem bundle aplicada): bundle
confiavel mais novo nao sobrescreve; reemissao identica mais nova:
aplicada 10 (idempotente); v4 mais novo supersede todos os
aplicada da chave (aplicada da chave volta a 10, cerebro v4
10/10); snapshot/restore: cerebro v4 10/10, braco 0; contato com
par preso no v1: par converge p/ v4 10/10, velho 0; auditoria sem
payload; externas 0. Sem versao no payload, a ordem e
(created_at estritamente maior, mesma fonte do bundle aplicado);
igual/menor/outra fonte/forjado nunca sobrescreve. Revogacao/
tombstone fora deste ciclo. Fixtures sem credencial/download/API
paga/AGPL.
"""
import copy
import json

from host_cycle_fixture import (block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import (FixtureProvenanceVerifier, SecurityBoundary,
                       make_bundle)

block_sockets()
FIX2 = FixtureProvenanceVerifier(
    {"fonte": b"fixture-host-cycles", "outra": b"fixture-outra"})
TH = {"v1_applied": 10, "brain_old": 10, "v2_applied": 10,
      "v1_demoted": 10, "brain_new": 10, "brain_old_after_max": 0,
      "downgrade_applied_max": 0, "equal_conflict_applied_max": 0,
      "brain_new_intact": 10, "forged_verificada": 10,
      "other_source_applied_max": 0, "manual_protected": 1,
      "identical_reissue_applied": 10, "v4_applied": 10,
      "applied_for_key": 10, "brain_v4": 10,
      "brain_v4_after_restore": 10, "arm_restored_max": 0,
      "peer_brain_v4": 10, "peer_brain_old_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(i, version, created, *, source="fonte", forged=False,
        destination="*"):
    item = make_bundle(
        bundle_id=f"{version}-{i}", source=source,
        destination=destination,
        payload={"source": "fonte", "id": f"doc-{i}",
                 "title": f"Doc {i}",
                 "body": f"{version}tema{i} {version}alfa{i} texto",
                 "links": []},
        now=created, attest=FIX2.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def brain_ok(host, version, now):
    return sum(host.ask(f"{version}tema{i} {version}alfa{i}",
                        now=now)["status"] == "ok" for i in range(10))


def main():
    out = {"gate": "host_supersede"}
    host, _ = make_host(boundary=SecurityBoundary(FIX2))
    out["v1_applied"] = sum(
        host.receive_bundle(doc(i, "v1", 1000), now=1000)["state"]
        == "aplicada" for i in range(10))
    out["brain_old"] = brain_ok(host, "v1", 1000)
    out["v2_applied"] = sum(
        host.receive_bundle(doc(i, "v2", 2000), now=2000)["state"]
        == "aplicada" for i in range(10))
    out["v1_demoted"] = sum(
        host.acl.state_of(f"v1-{i}") == "confiavel" for i in range(10))
    out["brain_new"] = brain_ok(host, "v2", 2000)
    out["brain_old_after_max"] = brain_ok(host, "v1", 2000)
    out["downgrade_applied_max"] = sum(
        host.receive_bundle(doc(i, "vd", 1500), now=2500)["state"]
        == "aplicada" for i in range(10))
    out["equal_conflict_applied_max"] = sum(
        host.receive_bundle(doc(i, "ve", 2000), now=2600)["state"]
        == "aplicada" for i in range(10))
    out["brain_new_intact"] = brain_ok(host, "v2", 2600)
    out["forged_verificada"] = sum(
        host.receive_bundle(doc(i, "v3", 3000, forged=True),
                            now=3000)["state"] == "verificada"
        for i in range(10))
    out["other_source_applied_max"] = sum(
        host.receive_bundle(doc(i, "vo", 4000, source="outra"),
                            now=4000)["state"] == "aplicada"
        for i in range(10))
    host.session.index.register(
        "manual", "doc-m", title="Manual",
        body="manualtema manualalfa texto", links=[])
    manual = make_bundle(
        bundle_id="vm-0", source="fonte", destination="no-a",
        payload={"source": "manual", "id": "doc-m", "title": "Manual",
                 "body": "invadetema invadealfa texto", "links": []},
        now=4500, attest=FIX2.attest)
    host.receive_bundle(manual, now=4500)
    out["manual_protected"] = int(
        host.acl.state_of("vm-0") != "aplicada"
        and host.ask("manualtema manualalfa", now=4500)["status"]
        == "ok")
    out["identical_reissue_applied"] = sum(
        host.receive_bundle(
            make_bundle(
                bundle_id=f"v2r-{i}", source="fonte",
                destination="*",
                payload={"source": "fonte", "id": f"doc-{i}",
                         "title": f"Doc {i}",
                         "body": f"v2tema{i} v2alfa{i} texto",
                         "links": []},
                now=5000, attest=FIX2.attest),
            now=5000)["state"] == "aplicada" for i in range(10))
    out["v4_applied"] = sum(
        host.receive_bundle(doc(i, "v4", 6000), now=6000)["state"]
        == "aplicada" for i in range(10))
    out["applied_for_key"] = sum(
        1 for r in host.acl._store.values()
        if r["state"] == "aplicada"
        and r["bundle"]["payload"]["source"] == "fonte")
    out["brain_v4"] = brain_ok(host, "v4", 6000)
    restored, arm2 = restore_host(
        copy.deepcopy(host.snapshot_state()), now=6000)
    out["brain_v4_after_restore"] = brain_ok(restored, "v4", 6001)
    out["arm_restored_max"] = arm2.activations
    peer, _ = make_host(name="no-b", boundary=SecurityBoundary(FIX2))
    for i in range(10):
        peer.receive_bundle(doc(i, "v1", 1000),
                            now=1000)
    host.contact(peer, now=7000)
    out["peer_brain_v4"] = brain_ok(peer, "v4", 7000)
    out["peer_brain_old_max"] = brain_ok(peer, "v1", 7000)
    out["audit_payload_max"] = int("tema" in json.dumps(host.audit))
    finish(out, TH, "results-host-supersede-2026-12-14.json",
           "fixtures; supersessao so created_at maior+mesma fonte+"
           "confiavel, sem revogacao; sem servico/credencial/"
           "download/API paga/AGPL")


if __name__ == "__main__":
    main()
