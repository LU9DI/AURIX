"""Gate pre-registrado ANTES de implementar (2026-12-14):
purga de cache obsoleto host/ACL/cerebro.

Falha esperada: revogacao/supersessao/despinagem tiram do indice,
mas copia exata aprendida no cache semantico (ex.: braco aprendeu
o mesmo corpo) segue servindo no cerebro -- e revive no restore.
Desenho fixado antes: transicao aplicada->nao-aplicada via host
(receive/frames/contato/promote/revalidate) purga do cache docs
com corpo EXATO do payload que saiu; corpo diferente/manual fica;
tombstone forjado nao censura cache; restore purga copia exata de
revogada e de aplicada que nao sobreviveu a reavaliacao.
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import copy

from host_cycle_fixture import (FIX, block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"applied": 10, "brain_before": 10, "forged_tomb_brain_kept": 1,
      "forged_tomb_cache_kept": 12, "revoked": 10,
      "brain_after_revoke_max": 0, "cache_after_revoke": 2,
      "manual_cache_kept": 1, "superseded": 10,
      "brain_old_after_supersede_max": 0,
      "brain_new_after_supersede": 10, "cache_after_supersede": 0,
      "unpin_demoted": 10, "brain_after_unpin_max": 0,
      "cache_after_unpin": 0, "repin_brain": 10,
      "contact_peer_brain_max": 0, "contact_peer_cache": 0,
      "promote_tomb_brain_max": 0, "promote_tomb_cache": 0,
      "restore_revoked_brain_max": 0, "restore_revoked_cache": 2,
      "restore_unpinned_brain_max": 0, "restore_unpinned_cache": 0,
      "arm_restored_max": 0, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def doc(i, created=1000, *, prefix="fonte", bid=None):
    return make_bundle(
        bundle_id=bid or f"v1-{i}", source="fonte", destination="*",
        payload={"source": "fonte", "id": f"doc-{i}",
                 "title": f"Doc {i}",
                 "body": f"{prefix}tema{i} {prefix}alfa{i} texto",
                 "links": []},
        now=created, attest=FIX.attest)


def tomb(i, created=1200, forged=False):
    item = make_bundle(
        bundle_id=f"t-forged-{i}" if forged else f"t-{i}", source="fonte", destination="*",
        payload={"source": "fonte", "id": f"doc-{i}", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=created, attest=FIX.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def seed(host, now=1000):
    applied = sum(host.receive_bundle(doc(i), now=now)["state"]
                  == "aplicada" for i in range(10))
    for i in range(10):  # copia exata aprendida pelo braco
        host.brain.cache.learn(
            title=f"consulta{i}",
            body=f"fontetema{i} fontealfa{i} texto",
            source="braco-online:busca", now=now)
    return applied


def brain(host, prefix, now):
    return sum(host.ask(f"{prefix}tema{i} {prefix}alfa{i}",
                        now=now)["status"] == "ok" for i in range(10))


def main():
    out = {"gate": "host_cache_purge"}
    host, _ = make_host()
    out["applied"] = seed(host)
    host.brain.cache.learn(title="manual", body="manualtema manualalfa",
                           source="manual", now=1000)
    host.brain.cache.learn(title="quase", body="quasetema quasealfa",
                           source="manual", now=1000)
    out["brain_before"] = brain(host, "fonte", 1100)
    # Forjado nao censura: cache e cerebro intactos.
    host.receive_bundle(tomb(0, 1150, forged=True), now=1150)
    out["forged_tomb_brain_kept"] = int(
        host.ask("fontetema0 fontealfa0", now=1150)["status"] == "ok")
    out["forged_tomb_cache_kept"] = len(host.brain.cache)
    out["revoked"] = sum(
        host.receive_bundle(tomb(i), now=1200)["state"] == "revogada"
        for i in range(10))
    out["brain_after_revoke_max"] = brain(host, "fonte", 1300)
    out["cache_after_revoke"] = len(host.brain.cache)
    out["manual_cache_kept"] = int(
        host.ask("manualtema manualalfa", now=1300)["status"] == "ok")
    # Restore com copia exata re-aprendida pos-revogacao: nao revive.
    for i in range(10):
        host.brain.cache.learn(
            title=f"consulta{i}",
            body=f"fontetema{i} fontealfa{i} texto",
            source="braco-online:busca", now=1400)
    restored, arm = restore_host(
        copy.deepcopy(host.snapshot_state()), now=1500)
    out["restore_revoked_brain_max"] = brain(restored, "fonte", 1500)
    out["restore_revoked_cache"] = len(restored.brain.cache)
    out["arm_restored_max"] = arm.activations
    # Supersessao: corpo antigo sai do cache, novo serve do indice.
    host2, _ = make_host(name="no-b")
    seed(host2)
    out["superseded"] = sum(
        host2.receive_bundle(doc(i, 1100, prefix="novo",
                                 bid=f"v2-{i}"), now=1100)["state"]
        == "aplicada" for i in range(10))
    out["brain_old_after_supersede_max"] = brain(host2, "fonte", 1200)
    out["brain_new_after_supersede"] = brain(host2, "novo", 1200)
    out["cache_after_supersede"] = len(host2.brain.cache)
    # Despinagem + re-pin.
    host3, _ = make_host(name="no-c")
    seed(host3)
    snap3 = copy.deepcopy(host3.snapshot_state())
    host3.acl.boundary.verifier = None
    out["unpin_demoted"] = host3.revalidate_trust(now=2000)["demoted"]
    out["brain_after_unpin_max"] = brain(host3, "fonte", 2000)
    out["cache_after_unpin"] = len(host3.brain.cache)
    host3.acl.boundary.verifier = FIX
    host3.promote_pending(now=2100)
    out["repin_brain"] = brain(host3, "fonte", 2100)
    restored3, _ = restore_host(snap3, now=2000,
                                boundary=SecurityBoundary(None))
    out["restore_unpinned_brain_max"] = brain(restored3, "fonte", 2000)
    out["restore_unpinned_cache"] = len(restored3.brain.cache)
    # Contato: tombstone chega ao par e purga o cache dele.
    peer, _ = make_host(name="no-d")
    seed(peer)
    source, _ = make_host(name="no-e")
    for i in range(10):
        source.receive_bundle(tomb(i), now=1200)
    source.contact(peer, now=1300)
    out["contact_peer_brain_max"] = brain(peer, "fonte", 1300)
    out["contact_peer_cache"] = len(peer.brain.cache)
    # Promocao tardia de tombstone revoga e purga.
    host6, _ = make_host(name="no-f")
    seed(host6)
    host6.acl.boundary.verifier = None
    for i in range(10):
        host6.receive_bundle(tomb(i), now=1200)
    host6.acl.boundary.verifier = FIX
    host6.promote_pending(now=1300)
    out["promote_tomb_brain_max"] = brain(host6, "fonte", 1300)
    out["promote_tomb_cache"] = len(host6.brain.cache)
    out["audit_payload_max"] = int("fontetema" in str(host.audit))
    finish(out, TH, "results-host-cache-purge-2026-12-14.json",
           "cache exato de revogado/substituido/despinado purgado; "
           "forjado nao censura; restore nao revive; fixtures")


if __name__ == "__main__":
    main()
