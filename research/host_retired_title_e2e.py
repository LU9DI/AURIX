"""Gate pre-registrado ANTES de implementar (2026-12-14):
titulo de retirado nao vaza host/ACL/cerebro.

Falha esperada confirmada por probe: purga/supressao so
olhavam o corpo -- cache/aprendido com titulo=corpo retirado
e corpo legitimo sobrevivem a revogacao, ask serve o corpo
legitimo com sources.title = texto retirado em claro, e o
snapshot carrega o titulo fora do registro ACL. Desenho
fixado antes: purga de cache/aprendido casa titulo OU corpo
(3 tipos: revogada/substituida/despinada, na retirada e no
snapshot/restore pelas mesmas funcoes); resposta cujo
sources.title casa com retirado e suprimida
(bloqueado_revogado) mesmo se a entrada e manual (manual
fica no indice, titulo retirado nao serve); legitimo
titulo/corpo serve; titulo contido em aplicada nova
(citando a antiga) fica. Limiares abaixo; fixtures sem
credencial/download/API paga/AGPL.
"""
import json

from host_cycle_fixture import (FIX, block_sockets, finish,
                                make_host, restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"cache_title_max": 0, "learned_title_max": 0,
      "ask_title_leak_max": 0, "manual_title_leak_max": 0,
      "manual_kept": 1, "legit_ok": 3, "applied_exception": 1,
      "snapshot_title_max": 0, "restore_title_leak_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(bid, text, created, doc_id="doc-0"):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="*",
        payload={"source": "fonte", "id": doc_id, "title": "Doc",
                 "body": text, "links": []},
        now=created, attest=FIX.attest)


def seed(host, old, i):
    host.brain.cache.learn(
        title=old, body=f"legittema{i} legitalfa{i} corpo cache",
        source="busca", now=1000)
    host.session.index.register(
        "aprendido", f"x{i}", title=old,
        body=f"legittema{i} legitalfa{i} corpo aprendido",
        links=[])
    host.brain.cache.learn(
        title=f"titulo legitimo {i}",
        body=f"bomtema{i} bomalfa{i} corpo legitimo",
        source="busca", now=1000)


def main():
    out = {k: 0 for k in TH if k != "fixed_before_running"}
    hosts = []
    for i, kind in enumerate(("revogada", "substituida",
                              "despinada")):
        old = f"velhotema{i} velhoalfa{i} texto velho completo"
        host, _ = make_host(name=f"no-{i}")
        host.receive_bundle(doc("v1", old, 1000), now=1000)
        seed(host, old, i)
        if kind == "revogada":
            host.receive_bundle(make_bundle(
                bundle_id="t-1", source="fonte", destination="*",
                payload={"source": "fonte", "id": "doc-0",
                         "title": "", "body": "", "links": [],
                         "revoked": True},
                now=1200, attest=FIX.attest), now=1200)
        elif kind == "substituida":
            host.receive_bundle(doc(
                "v2", f"novotema{i} novoalfa{i} texto novo",
                1100), now=1100)
        else:
            host.acl.boundary = SecurityBoundary(None)
            host.revalidate_trust(now=1200)
        hosts.append((host, old, i))
        out["cache_title_max"] += int(any(
            old in d["title"]
            for d in host.brain.cache._docs.values()))
        out["learned_title_max"] += int(any(
            old in e["title"]
            for (s, _), e in host.session.index._entries.items()
            if s == "aprendido"))
        asked = host.ask(f"legittema{i} legitalfa{i}", now=1300)
        out["ask_title_leak_max"] += int(old in json.dumps(asked))
        legit = host.ask(f"bomtema{i} bomalfa{i}", now=1301)
        out["legit_ok"] += int(legit["status"] == "ok")
        snap = host.snapshot_state()
        out["snapshot_title_max"] += int(
            old in json.dumps(snap["brain"])
            or old in json.dumps(snap["session"]))
        restored, _ = restore_host(snap, now=1400)
        asked = restored.ask(f"legittema{i} legitalfa{i}",
                             now=1400)
        out["restore_title_leak_max"] += int(
            old in json.dumps(asked))
        out["audit_payload_max"] += int(old in str(host.audit))
    # Manual: fica no indice, mas titulo retirado nao serve.
    host, old, _ = hosts[0]
    host.session.index.register(
        "manual", "m1", title=old,
        body="manualtema manualalfa corpo manual", links=[])
    asked = host.ask("manualtema manualalfa", now=1500)
    out["manual_title_leak_max"] = int(old in json.dumps(asked))
    out["manual_kept"] = int(
        host.session.index.get("manual", "m1") is not None)
    # Excecao: aplicada nova citando a antiga no corpo.
    host2, _ = make_host(name="no-exc")
    old2 = "citadotema citadoalfa texto citado completo"
    host2.receive_bundle(doc("v1", old2, 1000), now=1000)
    seed(host2, old2, 9)
    host2.receive_bundle(doc(
        "v2", f"novotema9 novoalfa9 cita: {old2}", 1100),
        now=1100)
    out["applied_exception"] = int(any(
        old2 in d["title"]
        for d in host2.brain.cache._docs.values()))
    finish(out, TH, "results-host-retired-title-2026-12-14.json",
           "titulo retirado purga cache/aprendido e nao serve em "
           "sources/snapshot/restore; manual fica, legitimo serve")


if __name__ == "__main__":
    main()
