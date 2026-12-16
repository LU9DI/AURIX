"""Gate pre-registrado ANTES de implementar (2026-12-14):
metadado retirado nao vaza host/ACL/cerebro.

Falha confirmada por probe: purga/supressao olhavam corpo e
titulo, nao os outros campos de texto -- cache com
source=corpo retirado (titulo/corpo legitimos) sobrevive e
ask serve sources.source em claro; aprendido com id/links =
token retirado sobrevive a retirada e ao restore. Desenho
fixado antes: cache purga se source casa; aprendido purga se
id ou links casam; links retirados sao removidos de entrada
manual (entrada fica, sem o link); sources.source retirado
suprime a resposta (manual fica); entrada de aplicada e
protegida (links do payload intactos, consistencia do
restore). 3 tipos: revogada/substituida/despinada.
Limiares abaixo; fixtures sem credencial/download/API/AGPL.
"""
import json

from host_cycle_fixture import (FIX, block_sockets, finish,
                                make_host, restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"cache_source_max": 0, "learned_meta_max": 0,
      "ask_meta_leak_max": 0, "manual_link_max": 0,
      "manual_kept": 1, "manual_source_leak_max": 0,
      "legit_ok": 3, "applied_links_kept": 1,
      "snapshot_meta_max": 0, "restore_meta_leak_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(bid, body, created, links=None):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc",
                 "body": body, "links": links or []},
        now=created, attest=FIX.attest)


def seed(host, tok, i):
    host.brain.cache.learn(
        title=f"titulo legitimo {i}",
        body=f"legittema{i} legitalfa{i} corpo cache",
        source=tok, now=1000)
    host.session.index.register(
        "aprendido", tok, title=f"titulo aprendido {i}",
        body=f"legittema{i} legitalfa{i} corpo aprendido",
        links=[])
    host.session.index.register(
        "aprendido", f"y{i}", title=f"titulo links {i}",
        body=f"linktema{i} linkalfa{i} corpo links",
        links=[tok])
    host.brain.cache.learn(
        title=f"titulo bom {i}",
        body=f"bomtema{i} bomalfa{i} corpo legitimo",
        source="busca", now=1000)


def main():
    out = {k: 0 for k in TH if k != "fixed_before_running"}
    hosts = []
    for i, kind in enumerate(("revogada", "substituida",
                              "despinada")):
        tok = f"velhotoken{i}alfa1234567890segredo"
        host, _ = make_host(name=f"no-{i}")
        host.receive_bundle(doc("v1", tok, 1000), now=1000)
        seed(host, tok, i)
        if kind == "revogada":
            host.receive_bundle(make_bundle(
                bundle_id="t-1", source="fonte", destination="*",
                payload={"source": "fonte", "id": "doc-0",
                         "title": "", "body": "", "links": [],
                         "revoked": True},
                now=1200, attest=FIX.attest), now=1200)
        elif kind == "substituida":
            host.receive_bundle(doc(
                "v2", f"novotema{i} novoalfa{i} texto novo", 1100),
                now=1100)
        else:
            host.acl.boundary = SecurityBoundary(None)
            host.revalidate_trust(now=1200)
        hosts.append((host, tok))
        out["cache_source_max"] += int(any(
            tok in d["source"]
            for d in host.brain.cache._docs.values()))
        out["learned_meta_max"] += int(any(
            tok == cid or tok in e["links"]
            for (s, cid), e in host.session.index._entries.items()
            if s == "aprendido"))
        asked = host.ask(f"legittema{i} legitalfa{i}", now=1300)
        out["ask_meta_leak_max"] += int(tok in json.dumps(asked))
        legit = host.ask(f"bomtema{i} bomalfa{i}", now=1301)
        out["legit_ok"] += int(legit["status"] == "ok")
        snap = host.snapshot_state()
        out["snapshot_meta_max"] += int(
            tok in json.dumps(snap["brain"]))
        restored, _ = restore_host(snap, now=1400)
        asked = restored.ask(f"legittema{i} legitalfa{i}",
                             now=1400)
        out["restore_meta_leak_max"] += int(
            tok in json.dumps(asked) or any(
                tok == cid or tok in e["links"]
                for (s, cid), e in
                restored.session.index._entries.items()
                if s == "aprendido"))
        out["audit_payload_max"] += int(tok in str(host.audit))
    host, tok = hosts[0]
    host.session.index.register(
        "manual", "m1", title="titulo manual",
        body="manualtema manualalfa corpo manual", links=[tok])
    host.session.index.register(
        tok, "m2", title="titulo manual dois",
        body="manualdois manualalfadois corpo", links=[])
    host.maintenance(now=1500)
    entry = host.session.index.get("manual", "m1")
    out["manual_link_max"] = int(
        entry is not None and tok in entry["links"])
    out["manual_kept"] = int(entry is not None)
    asked = host.ask("manualdois manualalfadois", now=1501)
    out["manual_source_leak_max"] = int(tok in json.dumps(asked))
    # Aplicada nova linkando o token antigo: payload intacto.
    host2, _ = make_host(name="no-exc")
    host2.receive_bundle(doc("v1", tok, 1000), now=1000)
    seed(host2, tok, 9)
    host2.receive_bundle(doc(
        "v2", "novoexc novoalfaexc texto novo", 1100,
        links=[tok]), now=1100)
    entry = host2.session.index.get("fonte", "doc-0")
    snap = host2.snapshot_state()
    restored, _ = restore_host(snap, now=1400)
    out["applied_links_kept"] = int(
        entry is not None and entry["links"] == [tok]
        and restored.session.index.get("fonte", "doc-0")
        ["links"] == [tok])
    finish(out, TH, "results-host-retired-metadata-2026-12-14.json",
           "source/id/links retirados purgam ou sao removidos; "
           "manual fica sem link, aplicada intacta")


if __name__ == "__main__":
    main()
