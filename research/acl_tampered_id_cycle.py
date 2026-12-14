"""Ciclo correcao E2 + host/ACL, limiares pre-fixados ANTES de
rodar/corrigir (2026-12-14). Fixtures locais; sem download,
credencial, radio, servico, API paga ou AGPL. Padrao de desenho:
integridade/autenticacao (BPv7 RFC9171/BPSec RFC9172-9173) antes
de deduplicacao; nao prova interoperabilidade.

E2 refeito: 50 broadcast x3, perda total em 2 -> aplicada 48,
duplicadas = entregues-48, 10 adulterados mesmo id ja aplicado
REJEITADOS (nao duplicada), aplicados 0, retorno 0.
Variantes mesmo id aplicado (10 cada): corpo/titulo/destino/ttl/
links/digest/atestacao forjada/campo credencial -> rejeitada 10,
original preservado aplicada 10, cerebro offline 10/10, braco 0.
Copia exata legitima -> duplicada 10, reaplica 0. Replay expirado
mesmo id -> expirada 10 (nao duplicada). Adulterado id novo ->
rejeitada 10 e legitimo posterior mesmo id aplica 10 (veneno nao
bloqueia). Promocao por copia atestada: verificada 10 (sem
atestacao) + copia atestada mesmo id/digest -> aplicada 10,
cerebro 10/10. Restart host apos rejeicoes: aplicada preservada
48, adulterado pos-restart rejeitado 10, cerebro 48/48 offline.
"""
import copy
import json

from host_cycle_fixture import (block_sockets, bundle, finish,
                                make_host, restore_host)

from aurix.acl import PassiveReceiver, encode_frame

block_sockets()
TH = {"e2_applied": 48, "e2_duplicates_suppressed": 78,
      "e2_tampered_rejected": 10,
      "e2_tampered_duplicate_suppressed_max": 0,
      "e2_tampered_applied_max": 0, "e2_return_path_max": 0,
      "variant_tampered_rejected": 80,
      "variant_original_preserved": 10,
      "variant_brain_offline": 10, "variant_arm_max": 0,
      "exact_duplicate": 10, "exact_reapplied_max": 0,
      "expired_replay_expired": 10,
      "expired_replay_duplicate_max": 0,
      "poison_rejected": 10, "poison_then_legit_applied": 10,
      "promote_before_verificada": 10,
      "promote_by_attested_copy_applied": 10,
      "promote_brain_offline": 10,
      "restart_applied_preserved": 48,
      "restart_tampered_rejected": 10,
      "restart_brain_offline": 48, "restart_arm_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def main():
    out = {"gate": "acl_tampered_id_cycle"}
    # E2 refeito (identico ao protocolo original)
    host, _ = make_host("no-r")
    receiver = PassiveReceiver(host.acl)
    cast = [bundle(i, "*", prefix="cast") for i in range(50)]
    delivered = duplicates = 0
    for round_ in range(3):
        batch = []
        for i, item in enumerate(cast):
            if i < 2:
                continue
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
    tc = receiver.receive_frames(tampered, now=1110)
    out["e2_applied"] = host.acl.counts()["aplicada"]
    out["e2_duplicates_suppressed"] = duplicates
    assert duplicates == delivered - 48
    out["e2_tampered_rejected"] = tc["rejeitada"]
    out["e2_tampered_duplicate_suppressed_max"] = tc["duplicada"]
    out["e2_tampered_applied_max"] = tc["aplicada"]
    out["e2_return_path_max"] = sum(
        hasattr(receiver, n)
        for n in ("send", "ack", "reply", "request"))

    # Variantes de adulteracao sobre id ja aplicado
    vhost, varm = make_host("no-v")
    base = [bundle(i, "no-v", prefix="var") for i in range(10)]
    for item in base:
        vhost.receive_bundle(item, now=1200)

    def variants(item):
        def mut(fn):
            x = copy.deepcopy(item)
            fn(x)
            return x
        return [
            mut(lambda x: x["payload"].update(
                body=x["payload"]["body"] + " x")),
            mut(lambda x: x["payload"].update(title="Outro")),
            mut(lambda x: x.update(destination="no-outro")),
            mut(lambda x: x.update(ttl_seconds=999999)),
            mut(lambda x: x["payload"].update(links=["var-0"])),
            mut(lambda x: x.update(digest="0" * 64)),
            mut(lambda x: x.update(attestation={
                "kind": "fixture", "value": "0" * 64})),
            mut(lambda x: x["payload"].update(token="fixture")),
        ]

    rejected = 0
    for item in base:
        for bad in variants(item):
            r = vhost.acl.receive(bad, now=1201)
            rejected += r["state"] == "rejeitada" \
                and not r["duplicate"]
    out["variant_tampered_rejected"] = rejected
    out["variant_original_preserved"] = sum(
        vhost.acl.state_of(f"var-{i}") == "aplicada"
        and " x" not in vhost.session.index.get(
            "fonte", f"vard-{i}")["body"] for i in range(10))
    out["variant_brain_offline"] = sum(
        vhost.ask(f"vartema{i} varalfa{i}", now=1202)["status"]
        == "ok" for i in range(10))
    out["variant_arm_max"] = varm.activations
    exact = [vhost.acl.receive(copy.deepcopy(x), now=1203)
             for x in base]
    out["exact_duplicate"] = sum(r["duplicate"] for r in exact)
    out["exact_reapplied_max"] = \
        vhost.acl.counts()["aplicada"] - 10
    out["expired_replay_expired"] = sum(
        vhost.acl.receive(copy.deepcopy(x),
                          now=1200 + 86401)["state"] == "expirada"
        for x in base)
    out["expired_replay_duplicate_max"] = sum(
        vhost.acl.receive(copy.deepcopy(x),
                          now=1200 + 86402)["duplicate"]
        for x in base)

    # Veneno id novo nao bloqueia legitimo posterior
    phost, _ = make_host("no-p")
    legit = [bundle(i, "no-p", prefix="ven") for i in range(10)]
    poison_rejected = 0
    for item in legit:
        bad = copy.deepcopy(item)
        bad["payload"]["body"] += " veneno"
        poison_rejected += phost.acl.receive(
            bad, now=1300)["state"] == "rejeitada"
    out["poison_rejected"] = poison_rejected
    out["poison_then_legit_applied"] = sum(
        phost.acl.receive(x, now=1301)["state"] == "aplicada"
        for x in legit)

    # Promocao por copia atestada do mesmo id/digest
    uhost, _ = make_host("no-u")
    attested = [bundle(i, "no-u", prefix="pro") for i in range(10)]
    for item in attested:
        bare = copy.deepcopy(item)
        bare["attestation"] = None
        uhost.acl.receive(bare, now=1400)
    out["promote_before_verificada"] = \
        uhost.acl.counts()["verificada"]
    out["promote_by_attested_copy_applied"] = sum(
        uhost.acl.receive(copy.deepcopy(x), now=1401)["state"]
        == "aplicada" for x in attested)
    out["promote_brain_offline"] = sum(
        uhost.ask(f"protema{i} proalfa{i}", now=1402)["status"]
        == "ok" for i in range(10))

    # Restart do host E2: preserva e segue rejeitando adulterado
    restored, rarm = restore_host(
        copy.deepcopy(host.snapshot_state()), now=1500)
    out["restart_applied_preserved"] = \
        restored.acl.counts()["aplicada"]
    rc = PassiveReceiver(restored.acl).receive_frames(
        tampered, now=1501)
    out["restart_tampered_rejected"] = rc["rejeitada"]
    out["restart_brain_offline"] = sum(
        restored.ask(f"casttema{i} castalfa{i}",
                     now=1502)["status"] == "ok"
        for i in range(2, 50))
    out["restart_arm_max"] = rarm.activations
    finish(out, TH, "results-acl-tampered-id-2026-12-14.json",
           "fixtures locais; integridade antes de dedup "
           "(BPv7/BPSec como referencia de desenho, sem interop); "
           "sem download/radio/servico/credencial/API paga/AGPL")


if __name__ == "__main__":
    main()
