"""Gate pre-registrado ANTES de implementar (2026-12-14):
resposta de consult com retirado nao serve nem fica em replay.

Falha esperada: tarefa legitima a outro agente cuja resposta
contem variante de corpo retirado (revogada/substituida/
despinada) volta ok, fica cacheada no registro de idempotencia
e replay devolve o retirado sem transporte; flush idem e
restore mantem payload injetado. Desenho fixado antes: host
suprime resposta que casa contencao normalizada (excecao
contido em aplicada) com bloqueado_revogado/outbound honesto
(transporte rodou, orcamento gasto nao se desfaz), purga o
registro do id (replay bloqueia de novo -- cache de dedup do
transporte injetado e do operador, fora do host -- nunca serve
retirado ao chamador), retirada/flush/restore purgam registro ok que
casa; resposta legitima e replay legitimo intactos. Limiares
abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import copy
import hashlib
import json

from host_cycle_fixture import (FIX, block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"kinds": 3, "reply_blocked": 3, "replay_blocked": 3,
      "seen_retired_max": 0, "flush_reply_purged": 3,
      "restore_seen_legit": 3, "legit_reply_ok": 3,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}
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


def handler(message):
    if "retirado" in str(message.payload):
        return {"resposta": VARIANT}
    return {"resposta": "ok"}


def consult(host, task, mid, now):
    return host.consult("agente-0", task, grant_id="root", now=now,
                        message_id=mid)


def scenario(kind, out):
    calls = []
    host, _ = make_host(name=f"no-{kind}", calls=calls,
                        transport_handler=handler)
    host.receive_bundle(doc(), now=1000)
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
    host.set_online(True)
    result = consult(host, "responda retirado", "q-r1", 1300)
    out["reply_blocked"] += int(
        result["status"] == "bloqueado_revogado"
        and not result.get("payload"))
    out["seen_retired_max"] += int(
        "fontetema0" in json.dumps(host.snapshot_state()["session"]
                                   ["seen"]))
    result = consult(host, "responda retirado", "q-r1", 1301)
    out["replay_blocked"] += int(
        result["status"] == "bloqueado_revogado"
        and not result.get("payload"))
    out["legit_reply_ok"] += int(
        consult(host, "legitima", "q-ok", 1302)["status"] == "ok")
    host.set_online(False)
    consult(host, "responda retirado flush", "q-f1", 1400)
    host.set_online(True)
    flushed = host.flush(now=1500)
    out["flush_reply_purged"] += int(
        flushed["session"]["sent"] == 1
        and "fontetema0" not in json.dumps(
            host.snapshot_state()["session"]["seen"])
        and consult(host, "responda retirado flush", "q-f1",
                    1501)["status"] == "bloqueado_revogado")
    # Restore com registro ok retirado injetado: purga, legitimo
    # segue replayavel.
    state = copy.deepcopy(host.snapshot_state())
    state["session"]["seen"].append({
        "message_id": "q-inj", "fingerprint": "0" * 64,
        "agent_id": "agente-0", "status": "ok",
        "payload": {"resposta": VARIANT}, "flagged": 0})
    state["session"] = rechecksum(state["session"])
    restored, _ = restore_host(rechecksum(state), calls=calls,
                               now=1700, boundary=boundary,
                               transport_handler=handler)
    replay = consult(restored, "legitima", "q-ok", 1700)
    out["restore_seen_legit"] += int(
        "fontetema0" not in json.dumps(
            restored.snapshot_state()["session"]["seen"])
        and replay["status"] == "ok" and replay["duplicate"])
    out["audit_payload_max"] += int(
        "fontetema" in str(host.audit)
        or "fontetema" in str(restored.audit))


def main():
    out = {"gate": "host_consult_reply", "kinds": 3,
           "reply_blocked": 0, "replay_blocked": 0,
           "seen_retired_max": 0, "flush_reply_purged": 0,
           "restore_seen_legit": 0, "legit_reply_ok": 0,
           "audit_payload_max": 0}
    for kind in ("revogada", "substituida", "despinada"):
        scenario(kind, out)
    finish(out, TH, "results-host-consult-reply-2026-12-14.json",
           "resposta consult/replay/flush/restore nao servem "
           "retirado dos 3 tipos; legitimo ok; fixtures")


if __name__ == "__main__":
    main()
