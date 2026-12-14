"""Gate pre-registrado ANTES de implementar (2026-12-14):
retirada purga copias de imediato host/ACL/cerebro.

Falha esperada confirmada por probe: copia variante pre-existente
em 'aprendido' sobrevive a revogacao/supersessao/despinagem (so
sai na proxima pergunta/flush/restore) e, no tombstone-first
(corpo nunca aplicado aqui), cache/pending/registro/aprendido
sobrevivem inteiros -- snapshot exporta o retirado fora da ACL.
Desenho fixado antes: toda entrada que pode retirar (receive/
frames/contato/promote/revalidate/manutencao) e o snapshot
purgam de imediato cache/aprendido/pending/outbox/registro que
casam contencao normalizada com qualquer retirado conhecido
(revogada/substituida/despinada), excecao contido em aplicada;
legitimo/manual ficam, tombstone forjado nao censura, corpo
retirado so resta no registro ACL (guarda anti-replay).
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import json

from host_cycle_fixture import FIX, block_sockets, finish, make_host
from aurix.acl import make_bundle

block_sockets()
TH = {"kinds": 3, "learned_purged": 3, "copies_purged": 3,
      "tomb_first_purged": 1, "contact_peer_purged": 1,
      "legit_kept": 3, "manual_kept": 3, "forged_no_censor": 1,
      "snapshot_clean": 3, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}
BODY = "fontetema0 fontealfa0 texto completo detalhado"
VARIANT = f"resumo previo {BODY} nota final"
LEGIT = "outrotema outroalfa texto legitimo"


def doc(created=1000, *, text=BODY, bid="v1-0"):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc 0",
                 "body": text, "links": []},
        now=created, attest=FIX.attest)


def tomb(*, forged=False):
    item = make_bundle(
        bundle_id="t-0", source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=1200, attest=FIX.attest)
    if forged:
        item["attestation"] = {"kind": "fixture", "value": "0" * 64}
    return item


def seed(host):
    host.brain.cache.learn(title="c", body=VARIANT,
                           source="braco-online:busca", now=900)
    host.brain.cache.learn(title="l", body=LEGIT,
                           source="braco-online:busca", now=900)
    host.session.index.register("aprendido", "doc-x", title="c",
                                body=VARIANT, links=[])
    host.session.index.register("aprendido", "doc-l", title="l",
                                body=LEGIT, links=[])
    host.session.index.register("manual", "m-0", title="M",
                                body=VARIANT, links=[])
    host.brain.pending.extend([VARIANT, LEGIT])
    host.session._seen["q-r"] = {
        "fingerprint": "0" * 64, "agent_id": "agente-0",
        "status": "ok", "payload": {"r": VARIANT}, "flagged": 0}
    host.session._seen["q-l"] = {
        "fingerprint": "1" * 64, "agent_id": "agente-0",
        "status": "ok", "payload": {"r": LEGIT}, "flagged": 0}


def copies_clean(host):
    state = host.snapshot_state()
    outside_acl = json.dumps(
        {k: state[k] for k in ("session", "brain")})
    learned = [cid for (src, cid), e
               in host.session.index._entries.items()
               if src == "aprendido" and "fontetema0" in e["body"]]
    return (not learned and "fontetema0" not in outside_acl
            and VARIANT not in host.brain.pending)


def legit_kept(host):
    return (any("outrotema" in d["body"]
                for d in host.brain.cache._docs.values())
            and ("aprendido", "doc-l") in host.session.index._entries
            and LEGIT in host.brain.pending
            and "q-l" in host.session._seen)


def scenario(kind, out):
    host, _ = make_host(name=f"no-{kind}")
    seed(host)
    host.receive_bundle(doc(), now=1000)
    if kind == "revogada":
        host.receive_bundle(tomb(), now=1200)
    elif kind == "substituida":
        host.receive_bundle(doc(
            1100, bid="v2-0",
            text="novotema0 novoalfa0 texto novo"), now=1100)
    else:
        host.acl.boundary.verifier = None
        host.revalidate_trust(now=1100)
    # Sem pergunta/consult/flush: purga tem de ser imediata.
    learned_gone = ("aprendido", "doc-x") not in \
        host.session.index._entries
    out["learned_purged"] += int(learned_gone)
    out["copies_purged"] += int(copies_clean(host))
    out["snapshot_clean"] += int(copies_clean(host))
    out["legit_kept"] += int(legit_kept(host))
    out["manual_kept"] += int(
        ("manual", "m-0") in host.session.index._entries)
    out["audit_payload_max"] += int("fontetema" in str(host.audit))


def main():
    out = {"gate": "host_retire_purge", "kinds": 3,
           "learned_purged": 0, "copies_purged": 0,
           "tomb_first_purged": 0, "contact_peer_purged": 0,
           "legit_kept": 0, "manual_kept": 0, "forged_no_censor": 0,
           "snapshot_clean": 0, "audit_payload_max": 0}
    for kind in ("revogada", "substituida", "despinada"):
        scenario(kind, out)
    # Tombstone-first: corpo nunca aplicado aqui.
    host, _ = make_host(name="no-tomb-first")
    seed(host)
    host.receive_bundle(tomb(), now=1200)
    host.receive_bundle(doc(), now=1300)
    out["tomb_first_purged"] = int(
        copies_clean(host) and legit_kept(host))
    # Contato: par com copias recebe tombstone+revogada e purga.
    src, _ = make_host(name="no-src")
    src.receive_bundle(doc(), now=1000)
    src.receive_bundle(tomb(), now=1200)
    peer, _ = make_host(name="no-peer")
    seed(peer)
    src.contact(peer, now=1400)
    out["contact_peer_purged"] = int(
        copies_clean(peer) and legit_kept(peer))
    # Tombstone forjado nao censura copia legitima pre-existente.
    host, _ = make_host(name="no-forged")
    seed(host)
    host.receive_bundle(doc(), now=1000)
    host.receive_bundle(tomb(forged=True), now=1200)
    out["forged_no_censor"] = int(
        ("aprendido", "doc-x") in host.session.index._entries
        and host.acl.state_of("v1-0") == "aplicada")
    finish(out, TH, "results-host-retire-purge-2026-12-14.json",
           "retirada purga copias de imediato 3 tipos+tomb-first+"
           "contato; legitimo/manual ficam; forjado nao censura; "
           "fixtures")


if __name__ == "__main__":
    main()
