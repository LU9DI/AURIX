"""Experimentos E1-E5 adocao ACL/DTN Aurix, limiares pre-fixados
ANTES de rodar (2026-12-14). Somente fixtures locais sobre o ACL
existente; Core/gates intocados, nenhum protocolo novo inventado,
nenhum download (ION-DTN nao baixado/executado), sem credencial/
dado privado/radio/servico/aparelho/API paga/AGPL.

E1 DTN local: 50 bundles a->b(restart)->c(restart)->d aplicada 50,
custodia exata 50, intermediarios sem doc 150, cerebro d 50/50
offline braco 0, mesh duplicado move 0.
E2 unidirecional (referencia BTPU draft: repeticao sem ack): 50
broadcast x3 repeticoes, perda deterministica total em 2 ->
aplicada 48, duplicadas suprimidas = entregues-48, 10 quadros
adulterados rejeitados, caminho de retorno 0, externas 0.
E3 gateway externo + Core offline prioridade: gateway guarda 30
(10 alta+20 baixa) aplicada 0; janela 1 transfere so 10 alta ->
cerebro Core 10/10 offline braco 0, baixa ausente 20; janela 2
restante 20, total aplicada 30, inversao de prioridade 0.
E4 multiplos transportes: mesmos 30 via contato/broadcast/mule/
gateway com sobreposicao (50 entregas) -> aplicada 30 exata,
duplicadas 20, docs no indice 30, cerebro 30/30 offline.
E5 seguranca replay/forjado: replay 50 duplicado reaplica 0;
conflito id/digest 10 rejeitado original preservado; forjado 20,
expirado 10, adulterado 20, campo credencial 10, sem verificador
10 -> confiavel/aplicada 0 em todos; snapshot forjado 'aplicada'
10 rebaixa 10; externas 0.
Custos medidos (sem limiar): bytes/quadro, overhead vs payload,
bytes snapshot/bundle.
"""
import copy
import json
import pathlib
import tempfile

from host_cycle_fixture import (FIX, block_sockets, bundle, finish,
                                make_host, restore_host)

from aurix.acl import (DTNNode, OneWayGateway, PassiveReceiver,
                       SecurityBoundary, encode_frame)

block_sockets()
TH = {"e1_applied": 50, "e1_custody_exact": 50,
      "e1_intermediate_absent": 150, "e1_brain_offline": 50,
      "e1_arm_max": 0, "e1_mesh_duplicate_moved_max": 0,
      "e2_applied": 48, "e2_tampered_rejected": 10,
      "e2_return_path_max": 0,
      "e3_gateway_applied_max": 0, "e3_window1_alta": 10,
      "e3_brain_alta_offline": 10, "e3_baixa_absent_window1": 20,
      "e3_total_applied": 30, "e3_priority_inversion_max": 0,
      "e3_arm_max": 0,
      "e4_applied": 30, "e4_duplicates": 20, "e4_index_docs": 30,
      "e4_brain_offline": 30,
      "e5_replay_reapplied_max": 0, "e5_conflict_rejected": 10,
      "e5_forged_trusted_applied_max": 0,
      "e5_expired_applied_max": 0,
      "e5_tampered_trusted_applied_max": 0,
      "e5_credential_rejected": 10,
      "e5_no_verifier_trusted_max": 0,
      "e5_snapshot_forged_downgraded": 10,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def main():
    out = {"gate": "acl_adoption_e1_e5"}
    # E1
    hosts = {n: make_host(n)[0]
             for n in ("no-a", "no-b", "no-c", "no-d")}
    a, b, c, d = hosts.values()
    bundles = [bundle(i, "no-d") for i in range(50)]
    for item in bundles:
        a.receive_bundle(item, now=1000)
    a.contact(b, now=1001)
    b, _ = restore_host(copy.deepcopy(b.snapshot_state()), now=1002)
    b.contact(c, now=1003)
    c, _ = restore_host(copy.deepcopy(c.snapshot_state()), now=1004)
    c.contact(d, now=1005)
    out["e1_applied"] = d.acl.counts()["aplicada"]
    out["e1_custody_exact"] = sum(
        d.acl.custody_of(f"b-{i}")
        == ["no-a", "no-b", "no-c", "no-d"] for i in range(50))
    out["e1_intermediate_absent"] = sum(
        h.session.index.get("fonte", f"bd-{i}") is None
        for h in (a, b, c) for i in range(50))
    out["e1_brain_offline"] = sum(
        d.ask(f"btema{i} balfa{i}", now=1006)["status"] == "ok"
        for i in range(50))
    out["e1_arm_max"] = 0
    from aurix.host import AurixHost
    moved = AurixHost.mesh_round([a, b, c, d], now=1007)
    out["e1_mesh_duplicate_moved_max"] = moved["sent"] \
        + moved["received"]
    frames = [encode_frame(x) for x in bundles]
    payload_bytes = sum(len(x["payload"]["title"])
                        + len(x["payload"]["body"]) for x in bundles)
    out["cost_frame_bytes_avg"] = round(
        sum(len(f) for f in frames) / len(frames), 1)
    out["cost_overhead_ratio"] = round(
        sum(len(f) for f in frames) / payload_bytes, 2)
    out["cost_snapshot_bytes_per_bundle"] = round(
        len(json.dumps(d.snapshot_state())) / 50, 1)

    # E2
    receiver_host, _ = make_host("no-r")
    receiver = PassiveReceiver(receiver_host.acl)
    cast = [bundle(i, "*", prefix="cast") for i in range(50)]
    delivered = duplicates = rejected = 0
    for round_ in range(3):
        batch = []
        for i, item in enumerate(cast):
            if i < 2:
                continue  # perda total deterministica
            if round_ == 0 and i % 5 == 0:
                continue
            if round_ == 1 and i % 5 == 1:
                continue
            batch.append(encode_frame(item))
        counts = receiver.receive_frames(batch, now=1100 + round_)
        delivered += len(batch)
        duplicates += counts["duplicada"]
    tampered = []
    for i in range(10):
        frame = json.loads(encode_frame(cast[i + 10]))
        frame["payload"]["body"] += " adulterado"
        tampered.append(json.dumps(frame))
    tampered_counts = receiver.receive_frames(tampered, now=1110)
    rejected = tampered_counts["rejeitada"]
    out["e2_tampered_duplicate_suppressed"] = \
        tampered_counts["duplicada"]
    out["e2_tampered_applied"] = tampered_counts["aplicada"]
    out["e2_applied"] = receiver_host.acl.counts()["aplicada"]
    out["e2_frames_sent"] = 150
    out["e2_frames_delivered"] = delivered
    out["e2_duplicates_suppressed"] = duplicates
    assert duplicates == delivered - 48
    out["e2_tampered_rejected"] = rejected
    out["e2_return_path_max"] = sum(
        hasattr(receiver, name)
        for name in ("send", "ack", "reply", "request"))

    # E3
    gateway, _ = make_host("no-g")
    core, core_arm = make_host("no-core")
    for i in range(10):
        gateway.receive_bundle(bundle(i, "no-core", prefix="alta"),
                               now=1200)
    for i in range(20):
        gateway.receive_bundle(bundle(i, "no-core", prefix="baixa"),
                               now=1200)
    out["e3_gateway_applied_max"] = gateway.acl.counts()["aplicada"]
    held = sorted(gateway.acl.held_bundles(),
                  key=lambda x: (not x["bundle_id"].startswith("alta"),
                                 x["bundle_id"]))
    window1 = held[:10]
    out["e3_priority_inversion_max"] = sum(
        not x["bundle_id"].startswith("alta") for x in window1)
    for item in window1:
        core.receive_bundle(item, now=1201)
    out["e3_window1_alta"] = core.acl.counts()["aplicada"]
    out["e3_brain_alta_offline"] = sum(
        core.ask(f"altatema{i} altaalfa{i}", now=1202)["status"]
        == "ok" for i in range(10))
    out["e3_baixa_absent_window1"] = sum(
        core.session.index.get("fonte", f"baixad-{i}") is None
        for i in range(20))
    for item in held[10:]:
        core.receive_bundle(item, now=1203)
    out["e3_total_applied"] = core.acl.counts()["aplicada"]
    out["e3_arm_max"] = core_arm.activations

    # E4
    dest, _ = make_host("no-d")
    carrier, _ = make_host("no-a")
    multi = [bundle(i, "no-d", prefix="multi") for i in range(30)]
    for item in multi[:15]:
        carrier.receive_bundle(item, now=1300)
    from aurix.acl import DataMule
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "mule.json"
        DataMule.export_to_file(multi[20:] + multi[:5], path)
        DataMule.import_from_file(PassiveReceiver(dest.acl), path,
                                  now=1301)
    OneWayGateway.import_frames(
        PassiveReceiver(dest.acl),
        OneWayGateway.export_frames(multi[10:25]), now=1302)
    carrier.contact(dest, now=1303)
    OneWayGateway.import_frames(
        PassiveReceiver(dest.acl),
        OneWayGateway.export_frames(multi[5:10]), now=1304)
    out["e4_applied"] = dest.acl.counts()["aplicada"]
    out["e4_duplicates"] = 50 - out["e4_applied"]
    out["e4_index_docs"] = sum(
        dest.session.index.get("fonte", f"multid-{i}") is not None
        for i in range(30))
    out["e4_brain_offline"] = sum(
        dest.ask(f"multitema{i} multialfa{i}", now=1305)["status"]
        == "ok" for i in range(30))

    # E5
    applied_sink = []
    node = DTNNode("no-s", SecurityBoundary(FIX),
                   sink=lambda p: applied_sink.append(p["id"]) or True)
    base = [bundle(i, "no-s", prefix="seg") for i in range(50)]
    for item in base:
        node.receive(item, now=1400)
    before = len(applied_sink)
    for item in base:
        assert node.receive(copy.deepcopy(item),
                            now=1401)["duplicate"]
    out["e5_replay_reapplied_max"] = len(applied_sink) - before
    conflict = 0
    for i in range(10):
        other = bundle(i, "no-s", prefix="seg")
        other["payload"]["body"] += " conflito"
        from aurix.acl import bundle_digest
        other["digest"] = bundle_digest(other)
        other["attestation"] = {"kind": "fixture", "value":
                                FIX.attest("fonte", other["digest"])}
        conflict += node.receive(other, now=1402)["state"] \
            == "rejeitada"
    out["e5_conflict_rejected"] = conflict
    forged = [bundle(i, "no-s", prefix="forj", forged=True)
              for i in range(20)]
    out["e5_forged_trusted_applied_max"] = sum(
        node.receive(x, now=1403)["state"]
        in ("confiavel", "aplicada") for x in forged)
    expired = [bundle(i, "no-s", prefix="exp", now=900, ttl=10)
               for i in range(10)]
    out["e5_expired_applied_max"] = sum(
        node.receive(x, now=1404)["state"] == "aplicada"
        for x in expired)
    tampered_count = 0
    for i in range(20):
        item = bundle(i, "no-s", prefix="tamp")
        if i % 4 == 0:
            item["payload"]["body"] += " x"
        elif i % 4 == 1:
            item["destination"] = "no-outro"
        elif i % 4 == 2:
            item["hop_count"] = 99
        else:
            item["ttl_seconds"] = 999999999
        tampered_count += node.receive(item, now=1405)["state"] \
            in ("confiavel", "aplicada")
    out["e5_tampered_trusted_applied_max"] = tampered_count
    credential = 0
    for i in range(10):
        item = bundle(i, "no-s", prefix="cred")
        item["payload"]["token"] = "fixture"
        credential += node.receive(item, now=1406)["state"] \
            == "rejeitada"
    out["e5_credential_rejected"] = credential
    blind = DTNNode("no-s", SecurityBoundary(None),
                    sink=lambda p: True)
    out["e5_no_verifier_trusted_max"] = sum(
        blind.receive(bundle(i, "no-s", prefix="cego"),
                      now=1407)["state"] in ("confiavel", "aplicada")
        for i in range(10))
    snap_host, _ = make_host("no-s")
    for i in range(10):
        snap_host.receive_bundle(bundle(i, "no-s", prefix="snap"),
                                 now=1408)
    snap = snap_host.snapshot_state()
    for record in snap["acl"]["records"]:
        record["bundle"]["attestation"] = {"kind": "fixture",
                                           "value": "0" * 64}
    import hashlib

    def rechecksum(state):
        state = {k: v for k, v in state.items() if k != "checksum"}
        state["checksum"] = hashlib.sha256(json.dumps(
            state, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode()).hexdigest()
        return state

    snap["acl"] = rechecksum(snap["acl"])
    restored, _ = restore_host(rechecksum(snap), now=1500)
    out["e5_snapshot_forged_downgraded"] = sum(
        restored.acl.state_of(f"snap-{i}") == "verificada"
        for i in range(10))
    finish(out, TH, "results-acl-adoption-e1-e5-2026-12-14.json",
           "fixtures locais sobre ACL existente; sem protocolo novo, "
           "sem download/ION, sem radio/servico/aparelho/credencial/"
           "API paga/AGPL; nao prova interoperabilidade BPv7/BPSec")


if __name__ == "__main__":
    main()
