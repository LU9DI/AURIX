"""Gate pre-registrado ANTES de implementar (2026-12-14):
conteudo substituido/barrado nao viaja host/ACL/cerebro.

Falha esperada confirmada por probe: bundle substituida
(confiavel/substituida) sai em held_bundles/frames e no contato
(sent=2: velho+novo); se o novo expirar/estourar hops no caminho,
o velho segue sozinho e aplica stale em par que nunca viu o
novo. Idem replay barrado pela guarda (confiavel/sink_recusou
com aplicada/tombstone mais nova da chave). Desenho fixado
antes: contato/mesh/held/frames nao transportam substituida
nem barrado-pela-guarda; aplicada nova, tombstone revogada e
custodia verificada legitima (destino outro) viajam normal;
despinada verificada e decisao de confianca local, fora deste
gate. Par termina na versao nova, sem registro do velho,
pergunta pelo velho nao vaza. Limiares abaixo; fixtures sem
credencial/download/API paga/AGPL.
"""
import json

from host_cycle_fixture import FIX, block_sockets, finish, make_host
from aurix.acl import OneWayGateway, make_bundle

block_sockets()
TH = {"held_stale_max": 0, "frames_stale_max": 0,
      "contact_stale_max": 0, "peer_new_applied": 1,
      "peer_old_ask_leak_max": 0, "tombstone_travels": 1,
      "custody_travels": 1, "mesh_stale_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}
OLD = "velhotema0 velhoalfa0 texto velho completo"
NEW = "novotema0 novoalfa0 texto novo completo"


def doc(created, text, bid, *, destination="*", doc_id="doc-0"):
    return make_bundle(
        bundle_id=bid, source="fonte", destination=destination,
        payload={"source": "fonte", "id": doc_id, "title": "Doc",
                 "body": text, "links": []},
        now=created, attest=FIX.attest)


def tomb():
    return make_bundle(
        bundle_id="t-1", source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-1", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=1200, attest=FIX.attest)


def main():
    out = {"gate": "host_stale_travel", "held_stale_max": 0,
           "frames_stale_max": 0, "contact_stale_max": 0,
           "peer_new_applied": 0, "peer_old_ask_leak_max": 0,
           "tombstone_travels": 0, "custody_travels": 0,
           "mesh_stale_max": 0, "audit_payload_max": 0}
    src, _ = make_host(name="no-src")
    src.receive_bundle(doc(1000, OLD, "v1-0"), now=1000)
    src.receive_bundle(doc(1100, NEW, "v2-0"), now=1100)
    # Custodia legitima p/ outro destino + tombstone de outra chave.
    src.receive_bundle(doc(1000, "custodiatema custodiaalfa texto",
                           "c-0", destination="no-outro",
                           doc_id="doc-2"), now=1100)
    src.receive_bundle(doc(1000, "mortotema mortoalfa texto morto",
                           "v1-1", doc_id="doc-1"), now=1100)
    src.receive_bundle(tomb(), now=1200)
    held = src.acl.held_bundles()
    out["held_stale_max"] = int(
        "velhotema0" in json.dumps(held)
        or "mortotema" in json.dumps(held))
    frames = OneWayGateway.export_frames(held)
    out["frames_stale_max"] = int(
        "velhotema0" in json.dumps(frames)
        or "mortotema" in json.dumps(frames))
    peer, _ = make_host(name="no-peer")
    src.contact(peer, now=1300)
    out["contact_stale_max"] = int(
        "v1-0" in peer.acl._store or "v1-1" in peer.acl._store)
    out["peer_new_applied"] = int(
        peer.acl.state_of("v2-0") == "aplicada"
        and peer.ask("novotema0 novoalfa0", now=1300)["status"]
        == "ok")
    asked = peer.ask("velhotema0 velhoalfa0", now=1301)
    out["peer_old_ask_leak_max"] = int(
        "velhotema" in str(asked.get("answer")))
    out["tombstone_travels"] = int(
        peer.acl.state_of("t-1") == "revogada")
    out["custody_travels"] = int("c-0" in peer.acl._store)
    # Mesh: terceiro par tambem nao recebe o velho.
    third, _ = make_host(name="no-third")
    type(src).mesh_round([src, peer, third], now=1400)
    out["mesh_stale_max"] = int(
        "v1-0" in third.acl._store or "v1-1" in third.acl._store)
    out["audit_payload_max"] = int(
        "velhotema" in str(src.audit) or "velhotema" in str(peer.audit))
    finish(out, TH, "results-host-stale-travel-2026-12-14.json",
           "substituida/barrado nao viaja held/frames/contato/mesh; "
           "novo/tombstone/custodia viajam; fixtures")


if __name__ == "__main__":
    main()
