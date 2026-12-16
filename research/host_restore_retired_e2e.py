"""Gate pre-registrado ANTES de implementar (2026-12-14):
restore nao revive retirado host/ACL/cerebro.

Falha esperada: restore so purga cache exato de revogada/aplicada
que nao sobreviveu; entrada 'aprendido' variante e cache de
substituida/despinada (snapshot pre-correcao, checksum refeito --
checksum sem chave nao e autenticacao) voltam e o cerebro
offline serve o retirado sem nenhuma pergunta previa purgar.
Desenho fixado antes: restore purga, antes de entregar o host,
cache e 'aprendido' que casam contencao normalizada com retirado
(revogada/substituida/despinada/aplicada-que-nao-sobreviveu),
exceto contido em aplicada; legitimo/manual/aplicada ficam.
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import copy
import hashlib
import json

from host_cycle_fixture import (FIX, block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"kinds": 3, "cache_kept_legit": 3, "learned_kept_legit": 3,
      "variant_ask_ok_max": 0, "variant_leak_max": 0,
      "legit_ask_ok": 3, "manual_ask_ok": 3,
      "applied_new_ok": 1, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}
BODY = "fontetema0 fontealfa0 texto completo detalhado"
VARIANT = f"resumo previo {BODY} nota final"


def doc(created=1000, *, text=BODY, bid="v1-0"):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc 0",
                 "body": text, "links": []},
        now=created, attest=FIX.attest)


def tomb():
    return make_bundle(
        bundle_id="t-0", source="fonte", destination="*",
        payload={"source": "fonte", "id": "doc-0", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=1200, attest=FIX.attest)


def rechecksum(state):
    state = {k: v for k, v in state.items() if k != "checksum"}
    state["checksum"] = hashlib.sha256(json.dumps(
        state, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
    return state


def inject_cache_variant(state):
    # Snapshot pre-correcao: cache variante ainda presente.
    title, source = "consulta", "braco-online:busca"
    doc_id = hashlib.sha256(
        f"{source}\x00{title}\x00{VARIANT}".encode()).hexdigest()[:16]
    state["brain"]["cache"]["docs"].append(
        {"id": doc_id, "title": title, "body": VARIANT,
         "source": source, "learned_at": 1000})
    state["brain"] = rechecksum(state["brain"])
    return rechecksum(state)


def scenario(kind):
    host, _ = make_host(name=f"no-{kind}")
    host.receive_bundle(doc(), now=1000)
    host.brain.cache.learn(title="legit", body="outrotema outroalfa",
                           source="braco-online:busca", now=1000)
    host.session.index.register("aprendido", "doc-legit",
                                title="legit",
                                body="outrotema outroalfa", links=[])
    host.session.index.register("aprendido", "doc-x",
                                title="consulta", body=VARIANT,
                                links=[])
    host.session.index.register("manual", "m-0", title="Manual",
                                body="manualtema manualalfa",
                                links=[])
    boundary = None
    if kind == "revogada":
        host.receive_bundle(tomb(), now=1200)
    elif kind == "substituida":
        host.receive_bundle(doc(
            1100, bid="v2-0",
            text="novotema0 novoalfa0 texto novo"), now=1100)
    else:  # despinada
        host.acl.boundary.verifier = None
        host.revalidate_trust(now=1100)
        boundary = SecurityBoundary(None)
    state = inject_cache_variant(copy.deepcopy(host.snapshot_state()))
    restored, _ = restore_host(state, now=1700, boundary=boundary)
    return restored


def main():
    out = {"gate": "host_restore_retired", "kinds": 3,
           "cache_kept_legit": 0, "learned_kept_legit": 0,
           "variant_ask_ok_max": 0, "variant_leak_max": 0,
           "legit_ask_ok": 0, "manual_ask_ok": 0,
           "applied_new_ok": 0, "audit_payload_max": 0}
    for kind in ("revogada", "substituida", "despinada"):
        host = scenario(kind)
        out["cache_kept_legit"] += int(len(host.brain.cache) == 1)
        out["learned_kept_legit"] += int(sum(
            1 for (s, _) in host.session.index._entries
            if s == "aprendido") == 1)
        asked = host.ask("fontetema0 fontealfa0", now=1700)
        out["variant_ask_ok_max"] += int(asked["status"] == "ok")
        out["variant_leak_max"] += int(
            "fontetema" in str(asked.get("answer")))
        out["legit_ask_ok"] += int(
            host.ask("outrotema outroalfa", now=1700)["status"]
            == "ok")
        out["manual_ask_ok"] += int(
            host.ask("manualtema manualalfa", now=1700)["status"]
            == "ok")
        if kind == "substituida":
            out["applied_new_ok"] = int(
                host.ask("novotema0 novoalfa0", now=1700)["status"]
                == "ok")
        out["audit_payload_max"] += int("fontetema" in str(host.audit))
    finish(out, TH, "results-host-restore-retired-2026-12-14.json",
           "restore purga cache/aprendido retirado dos 3 tipos; "
           "legitimo/manual/aplicada ficam; fixtures")


if __name__ == "__main__":
    main()
