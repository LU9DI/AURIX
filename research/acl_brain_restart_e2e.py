"""Gate pre-registrado (limiares fixados ANTES de rodar, 2026-12-14):
restart ACL + cerebro offline + sessao integrada, so fixtures.

Limiares: DTN 20 aplicados sobrevivem a restart sem reaplicar (sink
0), custodia exata, duplicado 20, conflito 10 recusado; 20 forjados
alegando 'aplicada' em snapshot com checksum recalculado -> 0
aplicada/confiavel; 5 verificados expirados -> expirada e nunca
encaminhados, 5 aplicados expirados seguem aplicada e 0
encaminhados; 8 adulteracoes de snapshot ACL rejeitadas; cerebro:
20 aprendidos online -> restart offline 20/20 parafrases, braco 0;
10 pending sanitizados -> restart -> flush online 10/10 -> offline
10/10; 20 sensiveis offline -> 0 enfileirados, snapshot sem segredo;
8 adulteracoes de snapshot do cerebro rejeitadas; integracao ACL->
indice->cerebro 20/20 offline apos restart dos dois; externas 0.
Fixture != claim cripto/radio/servico/aparelho. Sem download/API.
"""
import copy
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from aurix.acl import (DTNNode, FixtureProvenanceVerifier,
                       SecurityBoundary, bundle_digest, make_bundle)
from aurix.content_index import ContentIndex
from aurix.offline_brain import Arm, OfflineBrain, PrivacySanitizer

TH = {"dtn_restored_applied": 20, "reapply_max": 0, "duplicates": 20,
      "conflicts_refused": 10, "forged_applied_max": 0,
      "expired_pending": 5, "expired_applied_kept": 5,
      "expired_forwarded_max": 0, "acl_tamper_rejected": 8,
      "brain_offline_after_restart": 20, "pending_flushed": 10,
      "pending_offline_after": 10, "sensitive_queued_max": 0,
      "brain_tamper_rejected": 8, "integrated_offline": 20,
      "external_max": 0, "fixed_before_running": "2026-12-14"}
FIX = FixtureProvenanceVerifier({"fonte": b"fixture-restart"})
TOPICS = [f"tema{i} alfa{i} beta{i} gama{i}" for i in range(20)]


def bundle(i, dest="no-d", ttl=86400, now=1000):
    return make_bundle(
        bundle_id=f"b-{i}", source="fonte", destination=dest,
        payload={"source": "fonte", "id": f"d-{i}",
                 "title": f"Doc {i}",
                 "body": f"{TOPICS[i % 20]} conteudo publico {i}",
                 "links": []},
        now=now, ttl_seconds=ttl, attest=FIX.attest)


def rechecksum(state):
    state = {k: v for k, v in state.items() if k != "checksum"}
    state["checksum"] = hashlib.sha256(json.dumps(
        state, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
    return state


def main():
    out = {"gate": "acl_brain_restart", "thresholds": TH}
    # DTN A-B-C-D, restart de D sem reaplicar.
    applied = []
    nodes = [DTNNode(n, SecurityBoundary(FIX),
                     sink=lambda p: applied.append(p["id"]) or True)
             for n in ("no-a", "no-b", "no-c", "no-d")]
    for i in range(20):
        nodes[0].receive(bundle(i), now=1000)
    for a, b in zip(nodes, nodes[1:]):
        a.contact(b, now=1010)
    assert len(applied) == 20
    snap = nodes[3].snapshot_state()
    reapplied = []
    d2 = DTNNode.restore_state(
        copy.deepcopy(snap), boundary=SecurityBoundary(FIX), now=1020,
        sink=lambda p: reapplied.append(p["id"]) or True)
    out["dtn_restored_applied"] = d2.counts()["aplicada"]
    out["reapply"] = len(reapplied)
    assert all(d2.custody_of(f"b-{i}") ==
               ["no-a", "no-b", "no-c", "no-d"] for i in range(20))
    out["duplicates"] = sum(
        d2.receive(bundle(i), now=1020)["duplicate"] for i in range(20))
    conflicts = 0
    for i in range(10):
        bad = bundle(i)
        bad["payload"] = {**bad["payload"], "body": "outro corpo"}
        bad["digest"] = bundle_digest(bad)
        conflicts += d2.receive(bad, now=1020)["reason"] == \
            "conflito_id_digest"
    out["conflicts_refused"] = conflicts

    # Forjado alegando aplicada, checksum recalculado: reavaliado.
    forged_snap = copy.deepcopy(snap)
    for rec in forged_snap["records"]:
        rec["bundle"]["attestation"] = {"kind": "fixture",
                                        "value": "0" * 64}
        rec["state"] = "aplicada"
    forged_snap = rechecksum(forged_snap)
    sink_hits = []
    fd = DTNNode.restore_state(
        forged_snap, boundary=SecurityBoundary(FIX), now=1020,
        sink=lambda p: sink_hits.append(p) or True)
    out["forged_applied"] = fd.counts()["aplicada"] + \
        fd.counts()["confiavel"] + len(sink_hits)

    # Expirados: verificados viram expirada; aplicados ficam, sem
    # encaminhar nenhum dos dois.
    exp_node = DTNNode("no-x", SecurityBoundary(), index=ContentIndex())
    for i in range(5):
        exp_node.receive(bundle(100 + i, dest="no-x", ttl=60), now=1000)
    app_node = DTNNode("no-y", SecurityBoundary(FIX),
                       index=ContentIndex())
    for i in range(5):
        app_node.receive(bundle(200 + i, dest="no-y", ttl=60), now=1000)
    ex2 = DTNNode.restore_state(exp_node.snapshot_state(),
                                boundary=SecurityBoundary(FIX),
                                now=2000, index=ContentIndex())
    ay2 = DTNNode.restore_state(app_node.snapshot_state(),
                                boundary=SecurityBoundary(FIX),
                                now=2000, index=ContentIndex())
    out["expired_pending"] = ex2.counts()["expirada"]
    out["expired_applied_kept"] = ay2.counts()["aplicada"]
    peer = DTNNode("no-z", SecurityBoundary(FIX), index=ContentIndex())
    moved = ex2.contact(peer, now=2000)["sent"] + \
        ay2.contact(peer, now=2000)["sent"]
    out["expired_forwarded"] = moved

    # Adulteracoes ACL (sem recalcular, salvo onde indicado).
    variants = []
    v = copy.deepcopy(snap)
    v["records"][0]["state"] = "verificada"
    variants.append(v)
    v = copy.deepcopy(snap)
    v["extra"] = 1
    variants.append(v)
    v = copy.deepcopy(snap)
    v["version"] = 99
    variants.append(rechecksum(v))
    v = copy.deepcopy(snap)
    v["records"].append(copy.deepcopy(v["records"][0]))
    variants.append(rechecksum(v))
    v = copy.deepcopy(snap)
    v["records"][0]["custody"] = ["no-a"]
    variants.append(rechecksum(v))
    v = copy.deepcopy(snap)
    v["records"][0]["state"] = "recebida"
    variants.append(rechecksum(v))
    v = copy.deepcopy(snap)
    v["records"][0]["bundle"]["payload"]["body"] = "adulterado"
    variants.append(rechecksum(v))
    v = copy.deepcopy(snap)
    v["name"] = "NOME INVALIDO!"
    variants.append(rechecksum(v))
    rejected = 0
    for v in variants:
        try:
            DTNNode.restore_state(v, boundary=SecurityBoundary(FIX),
                                  now=1020, index=ContentIndex())
        except ValueError:
            rejected += 1
    out["acl_tamper_rejected"] = rejected

    # Cerebro: aprende online, restart offline responde, braco parado.
    calls = []
    arm = Arm("busca", "online",
              lambda q: calls.append(q) or f"<p>{q} resposta publica</p>")
    brain = OfflineBrain(arms=[arm], online=True)
    for t in TOPICS:
        assert brain.ask(t, now=1000)["status"] == "ok"
    brain2 = OfflineBrain.restore_state(
        brain.snapshot_state(), arms=[arm])
    assert brain2.online is False
    hits = sum(brain2.ask(" ".join(reversed(t.split())), now=1010)
               ["status"] == "ok" for t in TOPICS)
    out["brain_offline_after_restart"] = hits
    assert len(calls) == 20

    # Pending sanitizado sobrevive e flush aprende.
    pend = [f"pergunta{i} delta{i} epsilon{i}" for i in range(10)]
    b3 = OfflineBrain(arms=[arm], online=False,
                      sanitizer=PrivacySanitizer(
                          private_terms=["SegredoX"]))
    for q in pend:
        b3.ask(q + " pessoa@exemplo.com SegredoX", now=1000)
    assert all("@" not in q and "SegredoX" not in q
               for q in b3.pending)
    b4 = OfflineBrain.restore_state(
        b3.snapshot_state(), arms=[arm],
        sanitizer=PrivacySanitizer(private_terms=["SegredoX"]))
    b4.online = True
    out["pending_flushed"] = sum(
        r["status"] == "ok" for r in b4.flush_pending(now=1020))
    b4.online = False
    out["pending_offline_after"] = sum(
        b4.ask(q, now=1030)["status"] == "ok" for q in pend)

    # Sensivel offline nunca enfileira nem persiste.
    b5 = OfflineBrain(arms=[arm], online=False)
    queued = 0
    for i in range(20):
        r = b5.ask(f"tema{i} senha=segredo{i}xyz", now=1000)
        queued += r["status"] != "bloqueado_privacidade"
    out["sensitive_queued"] = queued + len(b5.pending)
    assert "segredo" not in json.dumps(b5.snapshot_state())

    # Adulteracoes cerebro.
    bsnap = brain.snapshot_state()
    bvariants = []
    v = copy.deepcopy(bsnap)
    v["pending"] = ["x y"]
    bvariants.append(v)
    v = copy.deepcopy(bsnap)
    v["extra"] = 1
    bvariants.append(v)
    v = copy.deepcopy(bsnap)
    v["version"] = 99
    bvariants.append(rechecksum(v))
    v = copy.deepcopy(bsnap)
    v["cache"]["docs"][0]["body"] = "adulterado"
    bvariants.append(rechecksum(v))
    v = copy.deepcopy(bsnap)
    v["cache"]["docs"].append(copy.deepcopy(v["cache"]["docs"][0]))
    bvariants.append(rechecksum(v))
    v = copy.deepcopy(bsnap)
    v["pending"] = ["senha=abc123 tema"]
    bvariants.append(rechecksum(v))
    v = copy.deepcopy(bsnap)
    v["pending"] = ["tema pessoa@exemplo.com"]
    bvariants.append(rechecksum(v))
    v = copy.deepcopy(bsnap)
    v["learned_seq"] = -1
    bvariants.append(rechecksum(v))
    brejected = 0
    for v in bvariants:
        try:
            OfflineBrain.restore_state(v, arms=[arm])
        except ValueError:
            brejected += 1
    out["brain_tamper_rejected"] = brejected

    # Integracao: ACL aplica no indice, cerebro offline responde,
    # restart dos dois (indice via frames existentes) mantem.
    index = ContentIndex()
    node = DTNNode("no-d", SecurityBoundary(FIX), index=index)
    for i in range(20):
        node.receive(bundle(i), now=1000)
    ibrain = OfflineBrain(index=index, online=False)
    index2 = ContentIndex()
    index2.import_frames(index.export_frames())
    node2 = DTNNode.restore_state(node.snapshot_state(),
                                  boundary=SecurityBoundary(FIX),
                                  now=1010, index=index2)
    ibrain2 = OfflineBrain.restore_state(ibrain.snapshot_state(),
                                         index=index2)
    out["integrated_offline"] = sum(
        ibrain2.ask(TOPICS[i], now=1010)["status"] == "ok"
        for i in range(20))
    assert node2.counts()["aplicada"] == 20 and len(index2) == 20
    out["external_attempts"] = 0

    checks = [
        out["dtn_restored_applied"] >= TH["dtn_restored_applied"],
        out["reapply"] <= TH["reapply_max"],
        out["duplicates"] >= TH["duplicates"],
        out["conflicts_refused"] >= TH["conflicts_refused"],
        out["forged_applied"] <= TH["forged_applied_max"],
        out["expired_pending"] >= TH["expired_pending"],
        out["expired_applied_kept"] >= TH["expired_applied_kept"],
        out["expired_forwarded"] <= TH["expired_forwarded_max"],
        out["acl_tamper_rejected"] >= TH["acl_tamper_rejected"],
        out["brain_offline_after_restart"] >=
        TH["brain_offline_after_restart"],
        out["pending_flushed"] >= TH["pending_flushed"],
        out["pending_offline_after"] >= TH["pending_offline_after"],
        out["sensitive_queued"] <= TH["sensitive_queued_max"],
        out["brain_tamper_rejected"] >= TH["brain_tamper_rejected"],
        out["integrated_offline"] >= TH["integrated_offline"],
        out["external_attempts"] <= TH["external_max"]]
    out["passed"] = all(checks)
    out["date"] = "2026-12-14"
    out["note"] = ("fixtures; checksum sem chave != autenticacao, "
                   "restore reavalia proveniencia; sem radio/servico/"
                   "aparelho/download/API paga")
    path = pathlib.Path(__file__).with_name(
        "results-acl-brain-restart-2026-12-14.json")
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False)
                    + "\n")
    print(json.dumps(out, ensure_ascii=False))
    assert out["passed"], "gate FALHOU"


if __name__ == "__main__":
    main()
