"""Gate pre-registrado ANTES de implementar (2026-12-14):
variante Unicode de retirado nao vaza host/ACL/cerebro.

Falha confirmada por probe: _norm so casefold+split, entao
corpo retirado com zero-width (U+200B), fullwidth ou acentos
trocados volta ok do braco, entra no cache e enfileira como
pergunta offline. Desenho fixado antes: normalizacao de
comparacao NFKC + remove format chars (Cf) e marcas
combinantes, mantendo contencao >=20, curto so exato
normalizado e excecao de aplicada (versao nova com a mesma
grafia acentuada serve). 3 tipos: revogada/substituida/
despinada x 3 variantes. Limiares abaixo; fixtures sem
credencial/download/API paga/AGPL.
"""
import json

from host_cycle_fixture import (FIX, block_sockets, finish,
                                make_host, restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"cache_variant_max": 0, "learned_variant_max": 0,
      "ask_variant_leak_max": 0, "offline_variant_max": 0,
      "legit_ok": 3, "applied_variant_kept": 1,
      "snapshot_variant_max": 0, "restore_variant_leak_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(bid, body, created):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc",
                 "body": body, "links": []},
        now=created, attest=FIX.attest)


def variants(tok):
    return (tok[:5] + "\u200b" + tok[5:],
            "".join(chr(0xFF01 + ord(c) - 0x21)
                    if "!" <= c <= "~" else c for c in tok),
            tok.replace("e", "é").replace("a", "à"))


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
        vars_ = variants(tok)
        arm_var = vars_[i]
        host, _ = make_host(
            name=f"no-{i}",
            arm_fn=lambda q, v=arm_var: f"<p>{v}</p>")
        host.receive_bundle(doc("v1", tok, 1000), now=1000)
        for j, var in enumerate(vars_):
            host.brain.cache.learn(
                title=f"titulo legitimo {i}{j}",
                body=f"legittema{i}{j} corpo {var}",
                source="busca", now=1000)
            host.session.index.register(
                "aprendido", f"y{i}{j}",
                title=f"titulo aprendido {i}{j}",
                body=f"aprendtema{i}{j} corpo {var}", links=[])
        retire(host, kind, i)
        out["cache_variant_max"] += int(any(
            var in d["body"] for var in vars_
            for d in host.brain.cache._docs.values()))
        out["learned_variant_max"] += int(any(
            var in e["body"] for var in vars_
            for (s, _c), e in host.session.index._entries.items()
            if s == "aprendido"))
        host.set_online(True)
        asked = host.ask("pergunta legitima qualquer", now=1300)
        out["ask_variant_leak_max"] += int(
            arm_var in json.dumps(asked, ensure_ascii=False)
            or any(arm_var in d["body"]
                   for d in host.brain.cache._docs.values()))
        host.set_online(False)
        host.ask(vars_[(i + 1) % 3], now=1301)
        out["offline_variant_max"] += int(bool(host.brain.pending))
        host.brain.cache.learn(
            title=f"titulo bom {i}",
            body=f"bomtema{i} bomalfa{i} corpo legítimo",
            source="busca", now=1000)
        legit = host.ask(f"bomtema{i} bomalfa{i}", now=1302)
        out["legit_ok"] += int(legit["status"] == "ok")
        snap = host.snapshot_state()
        out["snapshot_variant_max"] += int(any(
            var in json.dumps(snap["brain"], ensure_ascii=False)
            for var in vars_))
        restored, _ = restore_host(snap, now=1400)
        asked = restored.ask(f"legittema{i}0", now=1400)
        out["restore_variant_leak_max"] += int(any(
            var in json.dumps(asked, ensure_ascii=False)
            or any(var in e["body"]
                   for (s, _c), e in
                   restored.session.index._entries.items()
                   if s == "aprendido")
            for var in vars_))
        out["audit_payload_max"] += int(tok in str(host.audit))
    # Excecao: aplicada nova com grafia acentuada do token serve.
    tok = "velhotoken9alfa1234567890segredo"
    var = variants(tok)[2]
    host, _ = make_host(name="no-exc")
    host.receive_bundle(doc("v1", tok, 1000), now=1000)
    host.receive_bundle(doc("v2", var, 1100), now=1100)
    asked = host.ask(var, now=1300)
    out["applied_variant_kept"] = int(
        asked["status"] == "ok"
        and var in json.dumps(asked, ensure_ascii=False))
    finish(out, TH, "results-host-retired-unicode-2026-12-14.json",
           "variante zwsp/fullwidth/acento de retirado purga e "
           "nao serve nem enfileira; aplicada acentuada fica")


if __name__ == "__main__":
    main()
