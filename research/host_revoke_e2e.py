"""Gate pre-registrado ANTES de implementar (2026-12-14):
revogacao/tombstone de conteudo aplicado via ACL/host/cerebro.

Falha confirmada: payload com 'revoked' e rejeitado
(payload_keys) e conteudo 'aplicada' nunca sai do indice --
fonte nao consegue retirar o que publicou, nem impedir replay
do bundle antigo num par que ainda nao o viu.
Desenho fixado antes: tombstone = payload {source,id,title:'',
body:'',links:[],revoked:True}; so revoga se confiavel, destino
compativel, bundle source == payload source (aplicar conteudo
idem; custodia de outra fonte segue confiavel) e created_at
estritamente maior que o aplicada vigente da chave; remove do
indice, aplicada da chave -> 'revogada' (nao encaminha conteudo
revogado), tombstone fica 'revogada' como guarda: replay
created_at <= tombstone nunca reaplica, conteudo legitimo mais
novo que o tombstone reaplica (sem banimento eterno).
Tombstone antes do conteudo guarda a chave. Forjado/outra
fonte/downgrade/igual/manual/malformado nao revogam.
Intermediario so custodia. Promocao tardia revoga. Restore
mantem guarda sem reaplicar; poda nao remove revogada.
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import copy
import json

from host_cycle_fixture import (block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import (FixtureProvenanceVerifier, SecurityBoundary,
                       bundle_digest, make_bundle)

block_sockets()
FIX2 = FixtureProvenanceVerifier(
    {"fonte": b"fixture-host-cycles", "outra": b"fixture-outra"})
TH = {"v1_applied": 10, "brain_old": 10,
      "other_content_applied_max": 0,
      "forged_tomb_verificada": 10, "brain_after_forged": 10,
      "other_tomb_revogada_max": 0, "downgrade_tomb_revogada_max": 0,
      "equal_tomb_revogada_max": 0, "malformed_tomb_rejeitada": 2,
      "brain_intact": 10, "manual_protected": 1,
      "tomb_revogada": 10, "v1_revogada": 10, "brain_revoked_max": 0,
      "index_absent": 10, "replay_applied_max": 0,
      "replay_brain_max": 0, "reissue_newer_applied": 10,
      "brain_reissued": 10, "tomb2_revogada": 10,
      "brain_revoked2_max": 0, "guard_first_revogada": 10,
      "guard_old_applied_max": 0, "guard_brain_old_max": 0,
      "guard_newer_applied": 10, "guard_brain_new": 10,
      "intermediary_custody": 1, "dest_peer_revoked": 1,
      "promote_revoked": 1, "promote_brain_max": 0,
      "restore_brain_max": 0, "arm_restored_max": 0,
      "restore_replay_applied_max": 0, "peer_brain_revoked_max": 0,
      "peer_tomb_revogada": 10, "kept_revogada_min": 20,
      "post_purge_replay_applied_max": 0,
      "post_purge_brain_max": 0, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def doc(i, version, created, *, source="fonte", destination="*",
        ttl=86400):
    return make_bundle(
        bundle_id=f"{version}-{i}", source=source,
        destination=destination, ttl_seconds=ttl,
        payload={"source": "fonte", "id": f"doc-{i}",
                 "title": f"Doc {i}",
                 "body": f"{version}tema{i} {version}alfa{i} texto",
                 "links": []},
        now=created, attest=FIX2.attest)


def tomb(i, tag, created, *, source="fonte", destination="*",
         forged=False):
    item = make_bundle(
        bundle_id=f"{tag}-{i}", source=source,
        destination=destination,
        payload={"source": "fonte", "id": f"doc-{i}", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=created, attest=FIX2.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def brain_ok(host, version, now):
    return sum(host.ask(f"{version}tema{i} {version}alfa{i}",
                        now=now)["status"] == "ok" for i in range(10))


def main():
    out = {"gate": "host_revoke"}
    host, _ = make_host(boundary=SecurityBoundary(FIX2))
    out["v1_applied"] = sum(
        host.receive_bundle(doc(i, "v1", 1000), now=1000)["state"]
        == "aplicada" for i in range(10))
    out["brain_old"] = brain_ok(host, "v1", 1000)
    out["other_content_applied_max"] = int(host.receive_bundle(
        doc(0, "vx", 1500, source="outra"), now=1500)["state"]
        == "aplicada")
    out["forged_tomb_verificada"] = sum(
        host.receive_bundle(tomb(i, "tf", 3000, forged=True),
                            now=3000)["state"] == "verificada"
        for i in range(10))
    out["brain_after_forged"] = brain_ok(host, "v1", 3000)
    out["other_tomb_revogada_max"] = sum(
        host.receive_bundle(tomb(i, "to", 4000, source="outra"),
                            now=4000)["state"] == "revogada"
        for i in range(10))
    out["downgrade_tomb_revogada_max"] = sum(
        host.receive_bundle(tomb(i, "td", 500), now=4500)["state"]
        == "revogada" for i in range(10))
    out["equal_tomb_revogada_max"] = sum(
        host.receive_bundle(tomb(i, "te", 1000), now=4600)["state"]
        == "revogada" for i in range(10))
    bad = []
    for tag, mutate in (("tb1", lambda p: p.update(body="x")),
                        ("tb2", lambda p: p.update(revoked="yes"))):
        item = tomb(0, tag, 4700)
        mutate(item["payload"])
        item["digest"] = bundle_digest(item)
        item["attestation"] = {"kind": "fixture",
                               "value": FIX2.attest("fonte",
                                                    item["digest"])}
        bad.append(host.receive_bundle(item, now=4700)["state"])
    out["malformed_tomb_rejeitada"] = bad.count("rejeitada")
    out["brain_intact"] = brain_ok(host, "v1", 4700)
    host.session.index.register(
        "fonte", "doc-m", title="Manual",
        body="manualtema manualalfa texto", links=[])
    manual_tomb = make_bundle(
        bundle_id="tm-0", source="fonte", destination="no-a",
        payload={"source": "fonte", "id": "doc-m", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=4800, attest=FIX2.attest)
    out["manual_protected"] = int(
        host.receive_bundle(manual_tomb, now=4800)["state"]
        != "revogada"
        and host.ask("manualtema manualalfa", now=4800)["status"]
        == "ok")
    out["tomb_revogada"] = sum(
        host.receive_bundle(tomb(i, "t1", 5000), now=5000)["state"]
        == "revogada" for i in range(10))
    out["v1_revogada"] = sum(host.acl.state_of(f"v1-{i}")
                             == "revogada" for i in range(10))
    out["brain_revoked_max"] = brain_ok(host, "v1", 5000)
    out["index_absent"] = sum(
        host.session.index.get("fonte", f"doc-{i}") is None
        for i in range(10))
    out["replay_applied_max"] = sum(
        host.receive_bundle(doc(i, "vr", 1000), now=5500)["state"]
        == "aplicada" for i in range(10))
    out["replay_brain_max"] = brain_ok(host, "vr", 5500)
    out["reissue_newer_applied"] = sum(
        host.receive_bundle(
            make_bundle(
                bundle_id=f"v6-{i}", source="fonte", destination="*",
                ttl_seconds=30 * 86400,
                payload={"source": "fonte", "id": f"doc-{i}",
                         "title": f"Doc {i}",
                         "body": f"v1tema{i} v1alfa{i} texto",
                         "links": []},
                now=6000, attest=FIX2.attest),
            now=6000)["state"] == "aplicada" for i in range(10))
    out["brain_reissued"] = brain_ok(host, "v1", 6000)
    out["tomb2_revogada"] = sum(
        host.receive_bundle(tomb(i, "t2", 7000), now=7000)["state"]
        == "revogada" for i in range(10))
    out["brain_revoked2_max"] = brain_ok(host, "v1", 7000)
    # Tombstone antes do conteudo: guarda a chave.
    guard, _ = make_host(name="no-g",
                         boundary=SecurityBoundary(FIX2))
    out["guard_first_revogada"] = sum(
        guard.receive_bundle(tomb(i, "tg", 5000), now=5000)["state"]
        == "revogada" for i in range(10))
    out["guard_old_applied_max"] = sum(
        guard.receive_bundle(doc(i, "v1", 1000), now=5500)["state"]
        == "aplicada" for i in range(10))
    out["guard_brain_old_max"] = brain_ok(guard, "v1", 5500)
    out["guard_newer_applied"] = sum(
        guard.receive_bundle(doc(i, "v2", 6000), now=6000)["state"]
        == "aplicada" for i in range(10))
    out["guard_brain_new"] = brain_ok(guard, "v2", 6000)
    # Intermediario so custodia; destino revoga no contato.
    mid, _ = make_host(name="no-c", boundary=SecurityBoundary(FIX2))
    mid.receive_bundle(doc(0, "v1", 1000), now=1000)
    out["intermediary_custody"] = int(
        mid.receive_bundle(tomb(0, "tc", 2000, destination="no-d"),
                           now=2000)["state"] == "confiavel"
        and mid.ask("v1tema0 v1alfa0", now=2000)["status"] == "ok")
    dest, _ = make_host(name="no-d", boundary=SecurityBoundary(FIX2))
    mid.contact(dest, now=3000)
    out["dest_peer_revoked"] = int(
        dest.acl.state_of("tc-0") == "revogada"
        and dest.ask("v1tema0 v1alfa0", now=3000)["status"] != "ok")
    # Promocao tardia: sem verificador, depois pin chega.
    late, _ = make_host(name="no-e", boundary=SecurityBoundary())
    late.receive_bundle(doc(0, "v1", 1000), now=1000)
    late.receive_bundle(tomb(0, "tl", 2000), now=2000)
    late.acl.boundary.verifier = FIX2
    late.promote_pending(now=3000)
    out["promote_revoked"] = int(late.acl.state_of("tl-0")
                                 == "revogada")
    out["promote_brain_max"] = int(
        late.ask("v1tema0 v1alfa0", now=3000)["status"] == "ok")
    # Restore mantem guarda; par preso no v1 converge revogado.
    restored, arm2 = restore_host(
        copy.deepcopy(host.snapshot_state()), now=7000,
        boundary=SecurityBoundary(FIX2))
    out["restore_brain_max"] = brain_ok(restored, "v1", 7001)
    out["arm_restored_max"] = arm2.activations
    out["restore_replay_applied_max"] = sum(
        restored.receive_bundle(doc(i, "v1", 6000), now=7100)
        ["state"] == "aplicada" for i in range(10))
    peer, _ = make_host(name="no-b", boundary=SecurityBoundary(FIX2))
    for i in range(10):
        peer.receive_bundle(doc(i, "v1", 1000), now=1000)
    host.contact(peer, now=8000)
    out["peer_brain_revoked_max"] = brain_ok(peer, "v1", 8000)
    out["peer_tomb_revogada"] = sum(peer.acl.state_of(f"t2-{i}")
                                    == "revogada" for i in range(10))
    # Poda alem do TTL nao remove guarda revogada.
    host.maintenance(now=100000)
    out["kept_revogada_min"] = host.acl.counts()["revogada"]
    out["post_purge_replay_applied_max"] = sum(
        host.receive_bundle(
            make_bundle(
                bundle_id=f"vp-{i}", source="fonte", destination="*",
                ttl_seconds=30 * 86400,
                payload={"source": "fonte", "id": f"doc-{i}",
                         "title": f"Doc {i}",
                         "body": f"v1tema{i} v1alfa{i} texto",
                         "links": []},
                now=6000, attest=FIX2.attest),
            now=100000)["state"] == "aplicada" for i in range(10))
    out["post_purge_brain_max"] = brain_ok(host, "v1", 100000)
    out["audit_payload_max"] = int("tema" in json.dumps(host.audit))
    finish(out, TH, "results-host-revoke-2026-12-14.json",
           "fixtures; tombstone so confiavel+mesma fonte+created_at "
           "maior revoga e guarda replay; sem servico/credencial/"
           "download/API paga/AGPL")


if __name__ == "__main__":
    main()
