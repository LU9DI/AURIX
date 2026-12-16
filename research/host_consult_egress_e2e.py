"""Gate pre-registrado ANTES de implementar (2026-12-14):
retirado nao sai do host via consult/outbox/flush/restore.

Falha esperada: pergunta/pending do cerebro ja bloqueiam corpo
retirado (revogada/substituida/despinada), mas consult a outro
agente nao checa: tarefa contendo variante enfileira offline no
outbox da sessao, sai pelo transporte online, outbox pre-existente
sobrevive a retirada e sai no flush, e restore mantem item
injetado. Desenho fixado antes: host.consult com tarefa (texto ou
aninhada) que casa contencao normalizada com retirado (excecao
contido em aplicada) retorna bloqueado_revogado sem enfileirar,
sem transporte e sem gastar orcamento, inclusive replay de id
enfileirado antes da retirada; transicao que retira, flush e
restore purgam outbox (e registro queued) que casa; legitimo
enfileira/envia normal. Limiares abaixo; fixtures sem
credencial/download/API paga/AGPL.
"""
import copy
import hashlib
import json

from host_cycle_fixture import (FIX, block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"kinds": 3, "blocked_offline": 3, "blocked_online": 3,
      "blocked_replay": 3, "outbox_retired_max": 0,
      "transport_retired_max": 0, "budget_spent_blocked_max": 0,
      "flush_legit_ok": 3, "restore_outbox_legit": 3,
      "legit_consult_ok": 3, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}
BODY = "fontetema0 fontealfa0 texto completo detalhado"
VARIANT = f"resumo previo {BODY} nota final"
TASK = {"contexto": [VARIANT]}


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


def fingerprint(payload):
    return hashlib.sha256(json.dumps(
        {"agent": "agente-0", "scope": "consult",
         "payload": payload}, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()


def consult(host, task, mid, now):
    return host.consult("agente-0", task, grant_id="root", now=now,
                        message_id=mid)


def scenario(kind, out):
    calls = []
    host, _ = make_host(name=f"no-{kind}", calls=calls)
    host.receive_bundle(doc(), now=1000)
    # Outbox pre-existente: variante entrou antes da retirada.
    consult(host, TASK, "q-ret", 1001)
    consult(host, "tarefa legitima xyzq", "q-leg", 1002)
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
    out["outbox_retired_max"] += int(
        "fontetema0" in host.session.outbox.export_json())
    result = consult(host, VARIANT, "q-off", 1300)
    out["blocked_offline"] += int(
        result["status"] == "bloqueado_revogado"
        and len(host.session.outbox) == 1)
    result = consult(host, TASK, "q-ret", 1301)  # replay pre-retirada
    out["blocked_replay"] += int(
        result["status"] == "bloqueado_revogado")
    host.set_online(True)
    budget = host.session.ledger.remaining("root")
    result = consult(host, TASK, "q-on", 1400)
    out["blocked_online"] += int(
        result["status"] == "bloqueado_revogado" and not calls)
    out["budget_spent_blocked_max"] += int(
        host.session.ledger.remaining("root") != budget)
    flushed = host.flush(now=1500)
    out["flush_legit_ok"] += int(
        flushed["session"]["sent"] == 1 and calls == ["q-leg"]
        and len(host.session.outbox) == 0)
    out["legit_consult_ok"] += int(
        consult(host, "outra legitima", "q-ok", 1501)["status"]
        == "ok")
    out["transport_retired_max"] += int(
        any(mid in ("q-ret", "q-off", "q-on") for mid in calls))
    # Restore com outbox retirado injetado (checksums refeitos --
    # checksum sem chave nao e autenticacao): purga, legitimo fica.
    host.set_online(False)
    consult(host, "legitima pos restore", "q-leg2", 1600)
    state = copy.deepcopy(host.snapshot_state())
    outbox = json.loads(state["session"]["outbox"])
    item = copy.deepcopy(outbox["items"][0])
    item["message"]["message_id"] = "q-inj"
    item["message"]["payload"] = TASK
    outbox["items"].append(item)
    state["session"]["outbox"] = json.dumps(outbox)
    state["session"]["seen"].append({
        "message_id": "q-inj", "fingerprint": fingerprint(TASK),
        "agent_id": "agente-0", "status": "queued", "payload": None,
        "flagged": 0})
    state["session"] = rechecksum(state["session"])
    restored, _ = restore_host(rechecksum(state), calls=calls,
                               now=1700, boundary=boundary)
    out["restore_outbox_legit"] += int(
        "fontetema0" not in restored.session.outbox.export_json()
        and len(restored.session.outbox) == 1
        and consult(restored, TASK, "q-inj", 1700)["status"]
        == "bloqueado_revogado")
    out["audit_payload_max"] += int(
        "fontetema" in str(host.audit)
        or "fontetema" in str(restored.audit))


def main():
    out = {"gate": "host_consult_egress", "kinds": 3,
           "blocked_offline": 0, "blocked_online": 0,
           "blocked_replay": 0, "outbox_retired_max": 0,
           "transport_retired_max": 0,
           "budget_spent_blocked_max": 0, "flush_legit_ok": 0,
           "restore_outbox_legit": 0, "legit_consult_ok": 0,
           "audit_payload_max": 0}
    for kind in ("revogada", "substituida", "despinada"):
        scenario(kind, out)
    finish(out, TH, "results-host-consult-egress-2026-12-14.json",
           "consult/outbox/flush/restore nao vazam retirado "
           "dos 3 tipos; legitimo envia; fixtures")


if __name__ == "__main__":
    main()
