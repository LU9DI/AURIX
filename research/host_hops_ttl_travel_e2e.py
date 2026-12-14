"""Gate pre-registrado ANTES de implementar (2026-12-14):
bundle sem hops ou vencido nao viaja host/ACL/cerebro.

Falha esperada confirmada por probe: contato respeita
max_hops/TTL, mas held_bundles/frames/mule nao -- bundle
max_hops=0 aplicado local sai em held e aplica em par via
frames; vencido idem sai em held (par rejeita, mas o corpo
viaja em claro no arquivo/canal). Desenho fixado antes:
held_bundles(now) e export_held do host (relogio monotonico,
auditoria so contagem) nao exportam hop_count>=max_hops nem
vencido em now; exportacao consome 1 hop na copia (como
contato), entao ultimo hop aplica no par mas nao reexporta
nem encaminha. Local segue servindo no cerebro (aplicada
local nao e viagem); legitimo no limite, custodia e
tombstone viajam. Limiares abaixo; fixtures sem
credencial/download/API paga/AGPL.
"""
import json
import pathlib
import tempfile

from host_cycle_fixture import FIX, block_sockets, finish, make_host
from aurix.acl import DataMule, OneWayGateway, make_bundle

block_sockets()
TH = {"held_blocked_max": 0, "frames_blocked_max": 0,
      "mule_blocked_max": 0, "contact_blocked_max": 0,
      "peer_blocked_max": 0, "local_hops_ok": 1,
      "local_expired_ok": 1, "peer_legit_applied": 1,
      "peer_custody": 1, "tombstone_travels": 1,
      "export_hop_consumed": 1, "peer_reexport_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(bid, text, *, ttl=86400, hops=8, destination="*",
        doc_id=None):
    return make_bundle(
        bundle_id=bid, source="fonte", destination=destination,
        payload={"source": "fonte", "id": doc_id or bid,
                 "title": "Doc", "body": text, "links": []},
        now=1000, ttl_seconds=ttl, max_hops=hops,
        attest=FIX.attest)


def main():
    out = {k: 0 for k in TH if k != "fixed_before_running"}
    src, _ = make_host(name="no-src")
    src.receive_bundle(doc("h-0", "hopstema hopsalfa texto local",
                           hops=0), now=1000)
    src.receive_bundle(doc("e-0", "exptema expalfa texto local",
                           ttl=100), now=1000)
    src.receive_bundle(doc("l-0", "legittema legitalfa texto",
                           hops=1), now=1000)
    src.receive_bundle(doc("c-0", "custodiatema custodiaalfa texto",
                           destination="no-outro"), now=1000)
    src.receive_bundle(doc("v1-1", "mortotema mortoalfa texto",
                           doc_id="doc-1"), now=1000)
    src.receive_bundle(make_bundle(
        bundle_id="t-1", source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-1", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=1100, attest=FIX.attest), now=1100)
    peer_c, _ = make_host(name="no-pc")
    src.contact(peer_c, now=2000)
    out["contact_blocked_max"] = int(
        "h-0" in peer_c.acl._store or "e-0" in peer_c.acl._store)
    out["local_hops_ok"] = int(
        src.ask("hopstema hopsalfa", now=2000)["status"] == "ok")
    out["local_expired_ok"] = int(
        src.ask("exptema expalfa", now=2000)["status"] == "ok")
    held = src.export_held(now=2000)
    held_ids = {b["bundle_id"] for b in held}
    out["held_blocked_max"] = int(
        bool(held_ids & {"h-0", "e-0", "v1-1"})
        or "hopstema" in json.dumps(held)
        or "exptema" in json.dumps(held))
    frames = OneWayGateway.export_frames(held)
    out["frames_blocked_max"] = int(
        "hopstema" in json.dumps(frames)
        or "exptema" in json.dumps(frames))
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "mule.json"
        DataMule.export_to_file(held, path)
        text = path.read_text(encoding="utf-8")
    out["mule_blocked_max"] = int(
        "hopstema" in text or "exptema" in text)
    legit = next((b for b in held if b["bundle_id"] == "l-0"), None)
    out["export_hop_consumed"] = int(
        legit is not None and legit["hop_count"] == 1)
    peer, _ = make_host(name="no-peer")
    peer.receive_frames(frames, now=2000)
    out["peer_blocked_max"] = int(
        "h-0" in peer.acl._store or "e-0" in peer.acl._store
        or "hopstema" in str(peer.ask("hopstema hopsalfa",
                                      now=2000).get("answer")))
    out["peer_legit_applied"] = int(
        peer.acl.state_of("l-0") == "aplicada"
        and peer.ask("legittema legitalfa", now=2000)["status"]
        == "ok")
    out["peer_custody"] = int("c-0" in peer.acl._store)
    out["tombstone_travels"] = int(
        peer.acl.state_of("t-1") == "revogada")
    out["peer_reexport_max"] = int(
        "l-0" in {b["bundle_id"]
                  for b in peer.export_held(now=2000)})
    out["audit_payload_max"] = int(
        "hopstema" in str(src.audit) or "exptema" in str(src.audit))
    finish(out, TH, "results-host-hops-ttl-travel-2026-12-14.json",
           "sem hops/vencido nao viaja held/frames/mule/contato; "
           "export consome hop; local/legitimo/custodia/tombstone ok")


if __name__ == "__main__":
    main()
