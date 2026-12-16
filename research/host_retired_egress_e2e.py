"""Gate pre-registrado ANTES de implementar (2026-12-14):
retirado nao sai do host/ACL/cerebro via pergunta/pending/flush.

Falha esperada: corpo retirado (revogada/substituida/despinada)
ja nao serve de cache/aprendido/resposta, mas pergunta contendo
variante dele ainda enfileira offline (pending persiste em
snapshot), sai para o braco online e pending pre-existente sai
no flush/restore -- egresso do retirado que a purga nao cobre.
Desenho fixado antes: ask com pergunta que casa contencao
normalizada com retirado (excecao contido em aplicada) retorna
bloqueado_revogado sem enfileirar nem sair; transicao que retira
(receive/frames/contato/promote/revalidate), flush e restore
purgam pending/outbound que casam; pending legitimo fica e
resolve no flush. Limiares abaixo; fixtures sem credencial/
download/API paga/AGPL.
"""
import copy
import hashlib
import json

from host_cycle_fixture import (FIX, block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import SecurityBoundary, make_bundle

block_sockets()
TH = {"kinds": 3, "blocked_offline": 3, "blocked_online": 3,
      "pending_retired_max": 0, "arm_retired_max": 0,
      "flush_legit_ok": 3, "restore_pending_legit": 3,
      "legit_ask_ok": 3, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}
BODY = "fontetema0 fontealfa0 texto completo detalhado"
VARIANT = f"resumo previo {BODY} nota final"
LEGIT_Q = "pergunta legitima desconhecida xyzq"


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


def scenario(kind, out):
    sent = []
    host, _ = make_host(
        name=f"no-{kind}",
        arm_fn=lambda q: sent.append(q)
        or "<p>resposta legitima detalhada</p>")
    host.receive_bundle(doc(), now=1000)
    host.session.index.register("manual", "m-0", title="Manual",
                                body="manualtema manualalfa",
                                links=[])
    # Fila pre-existente: variante entrou antes da retirada.
    host.brain.pending.extend([VARIANT, LEGIT_Q])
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
    out["pending_retired_max"] += int(
        any("fontetema0" in q for q in host.brain.pending))
    result = host.ask(VARIANT, now=1300)
    out["blocked_offline"] += int(
        result["status"] == "bloqueado_revogado"
        and not result["outbound"])
    out["pending_retired_max"] += int(
        any("fontetema0" in q for q in host.brain.pending))
    host.set_online(True)
    result = host.ask(VARIANT, now=1400)
    out["blocked_online"] += int(
        result["status"] == "bloqueado_revogado"
        and not result["outbound"])
    flushed = host.flush(now=1500)
    out["flush_legit_ok"] += int(
        flushed["brain"] == ["ok"] and not host.brain.pending)
    out["arm_retired_max"] += int(
        any("fontetema0" in q for q in sent))
    # Restore com pending retirado injetado (checksum refeito --
    # checksum sem chave nao e autenticacao): purga, legitimo fica.
    state = copy.deepcopy(host.snapshot_state())
    state["brain"]["pending"] = [VARIANT, LEGIT_Q]
    state["brain"] = rechecksum(state["brain"])
    restored, _ = restore_host(rechecksum(state), now=1700,
                               boundary=boundary)
    out["restore_pending_legit"] += int(
        restored.brain.pending == [LEGIT_Q])
    out["legit_ask_ok"] += int(
        restored.ask("manualtema manualalfa", now=1700)["status"]
        == "ok")
    out["audit_payload_max"] += int(
        "fontetema" in str(host.audit)
        or "fontetema" in str(restored.audit))


def main():
    out = {"gate": "host_retired_egress", "kinds": 3,
           "blocked_offline": 0, "blocked_online": 0,
           "pending_retired_max": 0, "arm_retired_max": 0,
           "flush_legit_ok": 0, "restore_pending_legit": 0,
           "legit_ask_ok": 0, "audit_payload_max": 0}
    for kind in ("revogada", "substituida", "despinada"):
        scenario(kind, out)
    finish(out, TH, "results-host-retired-egress-2026-12-14.json",
           "pergunta/pending/flush/restore nao vazam retirado "
           "dos 3 tipos; pending legitimo resolve; fixtures")


if __name__ == "__main__":
    main()
