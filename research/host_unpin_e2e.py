"""Gate pre-registrado ANTES de implementar (2026-12-14):
despinagem/revalidacao de confianca host/ACL/cerebro.

Falha esperada: pin removido (chave comprometida/rotacao) nao
reavalia aplicada/confiavel/revogada ja guardados -- cerebro
segue servindo e contato segue propagando como confiavel.
Desenho fixado antes: revalidate_trust explicito reavalia
proveniencia no created_at (aplicada expirada mas confiavel
fica); quem nao confere mais rebaixa p/ verificada, aplicada
sai do indice se entrada confere com payload, manual/outra
fonte intactos, tombstone despinado perde guarda junto com o
conteudo. Re-pin + promote_pending reaplica/revoga de novo.
Par decide pela propria fronteira. Restore ja reavalia.
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import copy

from host_cycle_fixture import (block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import (FixtureProvenanceVerifier, SecurityBoundary,
                       make_bundle)

block_sockets()
FIX2 = FixtureProvenanceVerifier(
    {"fonte": b"fixture-host-cycles", "outra": b"fixture-outra"})
ONLY_OTHER = FixtureProvenanceVerifier({"outra": b"fixture-outra"})
TH = {"applied": 10, "brain_before": 10, "other_applied": 1,
      "demoted": 12, "removed_from_index": 10,
      "brain_after_unpin_max": 0, "index_absent": 10,
      "other_brain_kept": 1, "manual_kept": 1,
      "custody_demoted": 1, "tomb_demoted": 1,
      "expired_trusted_kept": 1, "revalidate_idempotent_max": 0,
      "peer_no_pin_applied_max": 0, "peer_no_pin_brain_max": 0,
      "repin_promoted_min": 12, "brain_after_repin": 10,
      "restore_unpinned_brain_max": 0, "arm_restored_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(i, created=1000, *, source="fonte", destination="*",
        ttl=86400, key=None):
    return make_bundle(
        bundle_id=f"v1-{source}-{key or i}", source=source,
        destination=destination, ttl_seconds=ttl,
        payload={"source": source, "id": key or f"doc-{i}",
                 "title": f"Doc {i}",
                 "body": f"{source}tema{i} {source}alfa{i} texto",
                 "links": []},
        now=created, attest=FIX2.attest)


def brain_ok(host, now):
    return sum(host.ask(f"fontetema{i} fontealfa{i}",
                        now=now)["status"] == "ok" for i in range(10))


def main():
    out = {"gate": "host_unpin"}
    host, _ = make_host(boundary=SecurityBoundary(FIX2))
    out["applied"] = sum(
        host.receive_bundle(doc(i), now=1000)["state"] == "aplicada"
        for i in range(10))
    # Custodia confiavel p/ outro no + tombstone de chave sem
    # conteudo + outra fonte aplicada + manual.
    host.receive_bundle(doc(0, destination="no-z", key="cust-0"),
                        now=1000)
    tomb = make_bundle(
        bundle_id="t-0", source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-t", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=1100, attest=FIX2.attest)
    host.receive_bundle(tomb, now=1100)
    other = doc(0, source="outra", key="doc-outra")
    out["other_applied"] = int(
        host.receive_bundle(other, now=1100)["state"] == "aplicada")
    host.session.index.register(
        "fonte", "doc-m", title="Manual",
        body="manualtema manualalfa texto", links=[])
    out["brain_before"] = brain_ok(host, 1200)
    # Despinagem: fronteira passa a confiar so em 'outra'.
    host.acl.boundary.verifier = ONLY_OTHER
    result = host.revalidate_trust(now=2000)
    out["demoted"] = result["demoted"]
    out["removed_from_index"] = result["removed_from_index"]
    out["brain_after_unpin_max"] = brain_ok(host, 2000)
    out["index_absent"] = sum(
        host.session.index.get("fonte", f"doc-{i}") is None
        for i in range(10))
    out["other_brain_kept"] = int(
        host.ask("outratema0 outraalfa0", now=2000)["status"] == "ok")
    out["manual_kept"] = int(
        host.ask("manualtema manualalfa", now=2000)["status"] == "ok")
    out["custody_demoted"] = int(
        host.acl.state_of("v1-fonte-cust-0") == "verificada")
    out["tomb_demoted"] = int(host.acl.state_of("t-0")
                              == "verificada")
    out["revalidate_idempotent_max"] = \
        host.revalidate_trust(now=2100)["demoted"]
    # Par sem pin nao aplica o que contato propagar rebaixado.
    peer, _ = make_host(name="no-b",
                        boundary=SecurityBoundary(ONLY_OTHER))
    host.contact(peer, now=2200)
    out["peer_no_pin_applied_max"] = peer.acl.counts()["aplicada"] \
        - int(peer.acl.state_of("v1-outra-doc-outra") == "aplicada")
    out["peer_no_pin_brain_max"] = brain_ok(peer, 2200)
    # Restore com fronteira despinada: cerebro nao revive.
    restored, arm2 = restore_host(
        copy.deepcopy(host.snapshot_state()), now=2200,
        boundary=SecurityBoundary(ONLY_OTHER))
    out["restore_unpinned_brain_max"] = brain_ok(restored, 2300)
    out["arm_restored_max"] = arm2.activations
    # Re-pin + promocao explicita reaplica.
    host.acl.boundary.verifier = FIX2
    out["repin_promoted_min"] = host.promote_pending(now=2400)
    out["brain_after_repin"] = brain_ok(host, 2400)
    # Aplicada expirada mas ainda confiavel: revalidar nao expira.
    host2, _ = make_host(name="no-c",
                         boundary=SecurityBoundary(FIX2))
    host2.receive_bundle(doc(0, ttl=60), now=1000)
    kept = host2.revalidate_trust(now=5000)
    out["expired_trusted_kept"] = int(
        kept["demoted"] == 0
        and host2.ask("fontetema0 fontealfa0", now=5000)["status"]
        == "ok")
    out["audit_payload_max"] = int("fontetema" in str(host.audit))
    finish(out, TH, "results-host-unpin-2026-12-14.json",
           "despinagem rebaixa aplicada/confiavel/revogada e tira "
           "do indice; re-pin promove; fixtures")


if __name__ == "__main__":
    main()
