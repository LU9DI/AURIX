"""Gate pre-registrado ANTES de implementar (2026-12-14):
retirado percent/HTML-entity nao vaza host/ACL/cerebro.

Probe antes de implementar registrado no commit deste
protocolo. Desenho fixado antes: a comparacao tambem
decodifica percent-encoding e entidades HTML do candidato
(1 nivel, junto de base64/hex) e aplica a mesma contencao
>=20, curto so exato decodificado e excecao de aplicada;
percent legitimo de outro conteudo nao censura.
3 tipos: revogada/substituida/despinada x percent/entity.
Limiares abaixo; fixtures sem credencial/download/API/AGPL.
"""
import urllib.parse
import json

from host_cycle_fixture import (FIX, block_sockets, finish,
                                make_host, restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"cache_encoded_max": 0, "learned_encoded_max": 0,
      "ask_encoded_leak_max": 0, "pending_encoded_max": 0,
      "consult_encoded_max": 0, "legit_encoded_ok": 1,
      "applied_encoded_kept": 1, "legit_ok": 3,
      "snapshot_encoded_max": 0, "restore_encoded_leak_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(bid, body, created):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc",
                 "body": body, "links": []},
        now=created, attest=FIX.attest)


def encoded(tok):
    return (urllib.parse.quote(tok, safe=""),
            "".join(f"&#{ord(c)};" for c in tok))


def retire(host, kind, i):
    if kind == "revogada":
        host.receive_bundle(make_bundle(
            bundle_id="t-1", source="fonte", destination="*",
            payload={"source": "fonte", "id": "doc-0", "title": "",
                     "body": "", "links": [], "revoked": True},
            now=1200, attest=FIX.attest), now=1200)
    elif kind == "substituida":
        host.receive_bundle(doc(
            "v2", f"novotema{i} novoalfa{i} texto novo", 1100),
            now=1100)
    else:
        host.acl.boundary = SecurityBoundary(None)
        host.revalidate_trust(now=1200)


def main():
    out = {k: 0 for k in TH if k != "fixed_before_running"}
    for i, kind in enumerate(("revogada", "substituida",
                              "despinada")):
        tok = f"velhotoken{i}alfa1234567890segredo"
        encs = encoded(tok)
        arm_enc = encs[i % 2]
        calls = []
        host, _ = make_host(
            name=f"no-{i}", calls=calls,
            arm_fn=lambda q, v=arm_enc: f"<p>{v}</p>")
        host.receive_bundle(doc("v1", tok, 1000), now=1000)
        for j, enc in enumerate(encs):
            host.brain.cache.learn(
                title=f"titulo legitimo {i}{j}",
                body=f"legittema{i}{j} corpo {enc}",
                source="busca", now=1000)
            host.session.index.register(
                "aprendido", f"y{i}{j}",
                title=f"titulo aprendido {i}{j}",
                body=f"aprendtema{i}{j} corpo {enc}", links=[])
        retire(host, kind, i)
        out["cache_encoded_max"] += int(any(
            enc in d["body"] for enc in encs
            for d in host.brain.cache._docs.values()))
        out["learned_encoded_max"] += int(any(
            enc in e["body"] for enc in encs
            for (s, _c), e in host.session.index._entries.items()
            if s == "aprendido"))
        host.set_online(True)
        asked = host.ask("pergunta legitima qualquer", now=1300)
        out["ask_encoded_leak_max"] += int(
            arm_enc in json.dumps(asked)
            or any(arm_enc in d["body"]
                   for d in host.brain.cache._docs.values()))
        host.set_online(False)
        host.ask(encs[(i + 1) % 2], now=1301)
        out["pending_encoded_max"] += int(bool(host.brain.pending))
        consulted = host.consult(
            "agente-0", {"q": encs[i % 2]}, grant_id="root",
            now=1302)
        out["consult_encoded_max"] += int(
            consulted["status"] == "ok" or bool(calls)
            or bool(host.session.outbox._queue))
        host.brain.cache.learn(
            title=f"titulo bom {i}",
            body=f"bomtema{i} bomalfa{i} corpo legitimo",
            source="busca", now=1000)
        legit = host.ask(f"bomtema{i} bomalfa{i}", now=1303)
        out["legit_ok"] += int(legit["status"] == "ok")
        snap = host.snapshot_state()
        out["snapshot_encoded_max"] += int(any(
            enc in json.dumps(snap["brain"]) for enc in encs))
        restored, _ = restore_host(snap, now=1400)
        asked = restored.ask(encs[0], now=1400)
        out["restore_encoded_leak_max"] += int(
            encs[0] in json.dumps(asked)
            or bool(restored.brain.pending)
            or any(enc in e["body"] for enc in encs
                   for (s, _c), e in
                   restored.session.index._entries.items()
                   if s == "aprendido"))
        out["audit_payload_max"] += int(tok in str(host.audit))
    # Percent legitimo de outro conteudo nao censura.
    legit_enc = urllib.parse.quote(
        "conteudo publico legitimo qualquer", safe="")
    host, _ = make_host(
        name="no-legit", arm_fn=lambda q: f"<p>{legit_enc}</p>")
    host.receive_bundle(doc(
        "v1", "velhotoken9alfa1234567890segredo", 1000), now=1000)
    retire(host, "revogada", 9)
    host.set_online(True)
    asked = host.ask("pergunta legitima qualquer", now=1300)
    out["legit_encoded_ok"] = int(asked["status"] == "ok"
                              and legit_enc in json.dumps(asked))
    # Excecao: codificado de aplicada nova serve.
    new_tok = "novotoken9alfa1234567890publico"
    new_enc = urllib.parse.quote(new_tok, safe="")
    host, _ = make_host(
        name="no-exc", arm_fn=lambda q: f"<p>{new_enc}</p>")
    host.receive_bundle(doc(
        "v1", "velhotoken9alfa1234567890segredo", 1000), now=1000)
    host.receive_bundle(doc("v2", new_tok, 1100), now=1100)
    host.set_online(True)
    asked = host.ask("pergunta legitima qualquer", now=1300)
    out["applied_encoded_kept"] = int(
        asked["status"] == "ok" and new_enc in json.dumps(asked))
    finish(out, TH, "results-host-retired-webencoded-2026-12-14.json",
           "percent/entity de retirado purga e nao serve, "
           "enfileira nem consulta; legitimo/aplicada ficam")


if __name__ == "__main__":
    main()
