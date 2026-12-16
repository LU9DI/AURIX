"""Gate pre-registrado ANTES de implementar (2026-12-14):
titulo do payload retirado nao vaza host/ACL/cerebro.

Falha confirmada por probe: ciclo anterior tratou titulo de
copia igual ao CORPO retirado; o titulo do proprio payload
retirado (texto longo unico, corpo diferente) nao entra no
conjunto retirado -- cache/aprendido com esse titulo e corpo
legitimo sobrevivem a revogacao, ask serve sources.title em
claro e snapshot/restore carregam. Desenho fixado antes:
textos retirados = corpos + titulos de payload retirado com
>=20 chars normalizados (titulo curto/generico nao censura),
menos corpos/titulos de aplicada (versao nova com mesmo
titulo longo e excecao, fica); purga/supressao/egresso ja
existentes passam a casar tambem esse titulo. 3 tipos:
revogada/substituida/despinada. Manual com titulo retirado
fica no indice sem servir; legitimo e titulo curto servem.
Limiares abaixo; fixtures sem credencial/download/API/AGPL.
"""
import json

from host_cycle_fixture import (FIX, block_sockets, finish,
                                make_host, restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"cache_title_max": 0, "learned_title_max": 0,
      "ask_title_leak_max": 0, "manual_title_leak_max": 0,
      "manual_kept": 1, "legit_ok": 3, "applied_same_title": 1,
      "short_title_kept": 1, "snapshot_title_max": 0,
      "restore_title_leak_max": 0, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def doc(bid, title, body, created):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": title,
                 "body": body, "links": []},
        now=created, attest=FIX.attest)


def seed(host, title, i):
    host.brain.cache.learn(
        title=title, body=f"legittema{i} legitalfa{i} corpo cache",
        source="busca", now=1000)
    host.session.index.register(
        "aprendido", f"x{i}", title=title,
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
        title = f"titulovelhotema{i} tituloalfa{i} segredo longo"
        host, _ = make_host(name=f"no-{i}")
        host.receive_bundle(doc(
            "v1", title, f"corpotema{i} corpoalfa{i} texto velho",
            1000), now=1000)
        seed(host, title, i)
        if kind == "revogada":
            host.receive_bundle(make_bundle(
                bundle_id="t-1", source="fonte", destination="*",
                payload={"source": "fonte", "id": "doc-0",
                         "title": "", "body": "", "links": [],
                         "revoked": True},
                now=1200, attest=FIX.attest), now=1200)
        elif kind == "substituida":
            host.receive_bundle(doc(
                "v2", f"titulonovotema{i} titulo novo longo aqui",
                f"novotema{i} novoalfa{i} texto novo", 1100),
                now=1100)
        else:
            host.acl.boundary = SecurityBoundary(None)
            host.revalidate_trust(now=1200)
        hosts.append((host, title))
        out["cache_title_max"] += int(any(
            title in d["title"]
            for d in host.brain.cache._docs.values()))
        out["learned_title_max"] += int(any(
            title in e["title"]
            for (s, _), e in host.session.index._entries.items()
            if s == "aprendido"))
        asked = host.ask(f"legittema{i} legitalfa{i}", now=1300)
        out["ask_title_leak_max"] += int(title in json.dumps(asked))
        legit = host.ask(f"bomtema{i} bomalfa{i}", now=1301)
        out["legit_ok"] += int(legit["status"] == "ok")
        snap = host.snapshot_state()
        out["snapshot_title_max"] += int(
            title in json.dumps(snap["brain"]))
        restored, _ = restore_host(snap, now=1400)
        asked = restored.ask(f"legittema{i} legitalfa{i}",
                             now=1400)
        out["restore_title_leak_max"] += int(
            title in json.dumps(asked))
        out["audit_payload_max"] += int(title in str(host.audit))
    host, title = hosts[0]
    host.session.index.register(
        "manual", "m1", title=title,
        body="manualtema manualalfa corpo manual", links=[])
    asked = host.ask("manualtema manualalfa", now=1500)
    out["manual_title_leak_max"] = int(title in json.dumps(asked))
    out["manual_kept"] = int(
        host.session.index.get("manual", "m1") is not None)
    # Excecao: aplicada nova com o MESMO titulo longo.
    host2, _ = make_host(name="no-exc")
    host2.receive_bundle(doc(
        "v1", title, "corpoexc corpoalfaexc texto velho", 1000),
        now=1000)
    seed(host2, title, 9)
    host2.receive_bundle(doc(
        "v2", title, "novoexc novoalfaexc texto novo", 1100),
        now=1100)
    out["applied_same_title"] = int(any(
        title in d["title"]
        for d in host2.brain.cache._docs.values()))
    # Titulo curto/generico retirado nao censura copia legitima.
    host3, _ = make_host(name="no-curto")
    host3.receive_bundle(doc(
        "v1", "Doc", "corpocurto corpoalfacurto texto", 1000),
        now=1000)
    host3.brain.cache.learn(
        title="Doc", body="curtotema curtoalfa corpo legitimo",
        source="busca", now=1000)
    host3.receive_bundle(make_bundle(
        bundle_id="t-1", source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=1200, attest=FIX.attest), now=1200)
    out["short_title_kept"] = int(
        host3.ask("curtotema curtoalfa", now=1300)["status"] == "ok")
    finish(out, TH,
           "results-host-retired-payload-title-2026-12-14.json",
           "titulo longo do payload retirado purga/suprime como "
           "corpo; mesmo titulo em aplicada e titulo curto ficam")


if __name__ == "__main__":
    main()
