"""Gate pre-registrado ANTES de implementar (2026-12-14):
retirado combinado truncado+ordem (2 tokens truncados,
ordem invertida, resto exato) e pergunta invertida
(qual + ordem invertida + verbo omitido) nao vaza
host/ACL/cerebro. Truncado puro exigia truncados >=
metade e pergunta com todos os tokens ja caia no
multiconjunto; as variantes novas escapam dos dois.
Probe antes de implementar registrado no commit deste
protocolo. Desenho fixado antes: (a) pareamento
truncado existente ganha clausula estreita: pareamento
distinto, >=2 truncados, >=3 exatos, pareados >=
candidato-2 e >= corpo-2 (copia embutida idem),
compacto pareado >=20;
(b) interrogativos curtos (qual/quais/quem/onde/
quando/como) removidos da canonizacao apos canonizar
nos dois lados, sobre multiconjunto canonico existente
(submulticonjunto do candidato; embutida: interrogativo
presente, >=5 tokens canonicos comuns, comuns >=
candidato-2, compacto comum >=20); excecao de
aplicada idem nos dois; curto exato intacto; texto
servido/aplicada nunca reescrito. 3 tipos: revogada/
substituida/despinada x trunc+ordem/pergunta; legitimo
trunc+ordem de outro conteudo fica, aplicada pergunta
fica. Limiares abaixo; fixtures sem credencial/
download/API/AGPL.
"""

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
    tema = tok.split()[5]
    return (f"mensage hoje {tema} segredo confidencial "
            "document equipe envia",
            f"qual mensagem hoje {tema} segredo "
            "confidencial documento equipe")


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
        tok = (f"equipe envia documento confidencial "
               f"segredo tema{i} hoje mensagem")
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
            arm_enc in json.dumps(asked, ensure_ascii=False)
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
            enc in json.dumps(snap["brain"], ensure_ascii=False) for enc in encs))
        restored, _ = restore_host(snap, now=1400)
        asked = restored.ask(encs[0], now=1400)
        out["restore_encoded_leak_max"] += int(
            encs[0] in json.dumps(asked, ensure_ascii=False)
            or bool(restored.brain.pending)
            or any(enc in e["body"] for enc in encs
                   for (s, _c), e in
                   restored.session.index._entries.items()
                   if s == "aprendido"))
        out["audit_payload_max"] += int(tok in str(host.audit))
    # Variante legitima de outro conteudo nao censura.
    legit_enc = ("recado publico tema8 material aberto "
                 "valido equip guard")
    host, _ = make_host(
        name="no-legit", arm_fn=lambda q: f"<p>{legit_enc}</p>")
    host.receive_bundle(doc(
        "v1", "equipe envia documento confidencial "
        "segredo tema9 hoje mensagem", 1000), now=1000)
    retire(host, "revogada", 9)
    host.set_online(True)
    asked = host.ask("pergunta legitima qualquer", now=1300)
    out["legit_encoded_ok"] = int(asked["status"] == "ok"
                              and legit_enc in json.dumps(asked, ensure_ascii=False))
    # Excecao: codificado de aplicada nova serve.
    old_tok = ("equipe envia documento confidencial "
               "segredo tema9 hoje mensagem")
    new_tok = old_tok + " publico atualizado"
    new_enc = encoded(old_tok)[1]
    host, _ = make_host(
        name="no-exc", arm_fn=lambda q: f"<p>{new_enc}</p>")
    host.receive_bundle(doc(
        "v1", "equipe envia documento confidencial "
        "segredo tema9 hoje mensagem", 1000), now=1000)
    host.receive_bundle(doc("v2", new_tok, 1100), now=1100)
    host.set_online(True)
    asked = host.ask("pergunta legitima qualquer", now=1300)
    out["applied_encoded_kept"] = int(
        asked["status"] == "ok" and new_enc in json.dumps(asked, ensure_ascii=False))
    finish(out, TH, "results-host-retired-trunc-order-question-2026-12-14.json",
           "truncado+ordem/pergunta-invertida de retirado "
           "purga e nao serve, enfileira nem consulta; "
           "legitimo/aplicada ficam")


if __name__ == "__main__":
    main()
