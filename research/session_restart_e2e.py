"""Restart completo da sessao: ledger persistido no snapshot v2.

Gate fixado ANTES de implementar (2026-12-14). PASSOU iff:
1. Snapshot v2 restaura SEM ledger externo: 20 concessoes filhas com
   orcamento restante exato 20/20 e 5 revogadas seguem revogadas.
2. Fila offline 20 (5 de concessao revogada apos enfileirar): apos
   restart+flush, 15 enviadas correlacionadas/5 descartadas, gasto
   so nas enviadas.
3. Protocolo apos restart: descoberta top-1 20/20, consulta nova com
   message_id automatico nao reutilizado.
4. Celular apos restart: plano 20/20 sob concessao restaurada;
   revogar no meio para em 7/20 gastando so 7.
5. Adulteracao: 8 variantes do ledger no snapshot (escopo alargado,
   gasto negativo/acima do orcamento, pai ausente, profundidade
   errada, revogada desconhecida, escopos do usuario alargados via
   raiz, duplicada, validade da filha estendida) rejeitadas sem
   restaurar nada; snapshot v1 sem ledger externo recusado, com
   ledger explicito aceito (compatibilidade).
6. Privacidade: snapshot sem campos credencial/privado; externas==0.
Fixtures locais; sem servico/aparelho real, sem claim externo.
"""
from __future__ import annotations
import copy
import json
import os
import pathlib
import socket
import sys
from datetime import UTC, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ["AURIX_OFFLINE"] = "1"
THRESHOLDS = {"grants_exact_min": 20, "revoked_kept": 5,
 "flush_sent": 15, "flush_dropped": 5, "discover_top1_min": 20,
 "mobile_steps": 20, "mobile_stop_at": 7, "tamper_rejected_min": 8,
 "external_attempts_max": 0, "fixed_before_running": "2026-12-14"}

def main():
    attempts = {"n": 0}
    def blocked(*a, **k):
        attempts["n"] += 1
        raise AssertionError("external network")
    socket.create_connection = socket.getaddrinfo = blocked
    socket.socket.connect = blocked
    from aurix.agent_protocol import AgentCard, AgentDirectory, LocalAgentNode
    from aurix.content_index import ContentIndex
    from aurix.delegation import DelegationLedger
    from aurix.mobile import MobileAction, MobileSession, SimulatedDevice
    from aurix.session import AurixSession

    directory, transports = AgentDirectory(), {}
    for i in range(20):
        card = AgentCard(agent_id=f"agente-{i}", label="local",
                         capabilities=[f"tema{i}"],
                         description=f"Especialista numero {i}")
        directory.register(card)
        transports[card.agent_id] = LocalAgentNode(
            card, lambda m, i=i: {"resposta": f"ok {i}"}).handle
    ledger = DelegationLedger(user_scopes={"consult", "operate"})
    ledger.issue_root("root", holder="aurix",
                      scopes={"consult", "operate"}, budget=1000,
                      expires_at=1000)
    for i in range(20):
        ledger.delegate(f"sub-{i}", parent_id="root", holder=f"sub{i}",
                        scopes={"consult"}, budget=50, expires_at=900)
        ledger.spend(f"sub-{i}", scope="consult", amount=i % 7, now=10) \
            if i % 7 else None
    apps = [f"app-{i}" for i in range(5)]
    def make_mobile():
        return MobileSession(SimulatedDevice("android", apps),
            permissions={"accessibility", "overlay"},
            authorized_apps=set(apps), authorized_scopes={"operate"})
    session = AurixSession(directory=directory, ledger=ledger,
                           index=ContentIndex(), transports=transports,
                           mobile=make_mobile(), host="aurix")
    first = session.consult("agente-0", "antes", grant_id="root", now=10)
    for i in range(20):  # fila offline sob cada filha
        session.consult(f"agente-{i}", f"offline {i}",
                        grant_id=f"sub-{i}", now=20, online=False,
                        message_id=f"off-{i}")
    for i in range(0, 20, 4):  # revoga 5 depois de enfileirar
        ledger.revoke(f"sub-{i}")
    expected_remaining = {f"sub-{i}": ledger.remaining(f"sub-{i}")
                          for i in range(20)}
    state = session.snapshot_state()
    assert state["version"] == 2 and "ledger" in state, state.keys()

    # 1-2. restart sem ledger externo; fila revalidada
    restored = AurixSession.restore_state(
        copy.deepcopy(state), transports=transports,
        mobile=make_mobile(), host="aurix")
    grants_exact = sum(restored.ledger.remaining(g) == v
                       for g, v in expected_remaining.items())
    revoked_kept = sum(restored.ledger.is_revoked(f"sub-{i}")
                       for i in range(0, 20, 4))
    flush = restored.flush(now=30, online=True)
    spent_sent = sum(expected_remaining[f"sub-{i}"]
                     - restored.ledger.remaining(f"sub-{i}")
                     for i in range(20) if i % 4)

    # 3. protocolo apos restart
    top1 = sum(restored.discover_open(f"tema{i}",
               capability=f"tema{i}")["agent_id"] == f"agente-{i}"
               for i in range(20))
    again = restored.consult("agente-0", "depois", grant_id="root", now=40)
    id_fresh = again["message_id"] != first["message_id"]

    # 4. celular apos restart + revogacao no meio
    plan = [MobileAction("tap", apps[i % 5], target=f"item-{i}")
            for i in range(20)]
    mob = restored.run_mobile_plan(plan, grant_id="root", now=50)
    restored.ledger.delegate("mob", parent_id="root", holder="mob",
                             scopes={"operate"}, budget=50,
                             expires_at=900)
    def revoke_at_7(index, action):
        if index == 7:
            restored.ledger.revoke("mob")
    stopped = restored.run_mobile_plan(plan, grant_id="mob", now=60,
                                       before_step=revoke_at_7)
    mob_spent = 50 - restored.ledger.remaining("mob")

    # 5. adulteracoes do ledger embutido
    def tamper(fn):
        bad = copy.deepcopy(state)
        data = json.loads(bad["ledger"])
        fn(data)
        bad["ledger"] = json.dumps(data)
        try:
            AurixSession.restore_state(bad, transports=transports)
            return 0
        except (ValueError, PermissionError):
            return 1
    def grant(data, gid):
        return next(g for g in data["grants"] if g["grant_id"] == gid)
    variants = [
        lambda d: grant(d, "sub-1").update(scopes=["consult", "admin"]),
        lambda d: grant(d, "sub-1").update(spent=-1),
        lambda d: grant(d, "sub-1").update(spent=999),
        lambda d: grant(d, "sub-1").update(parent_id="fantasma"),
        lambda d: grant(d, "sub-1").update(depth=5),
        lambda d: d.update(revoked=["fantasma"]),
        lambda d: grant(d, "root").update(scopes=["consult", "operate",
                                                  "admin"]),
        lambda d: d["grants"].append(dict(grant(d, "sub-1"))),
        lambda d: grant(d, "sub-1").update(expires_at=9999),
    ]
    tamper_rejected = sum(tamper(fn) for fn in variants)
    v1 = {k: v for k, v in state.items()
          if k not in ("ledger", "counter")}
    v1["version"] = 1
    try:
        AurixSession.restore_state(copy.deepcopy(v1),
                                   transports=transports)
        v1_without_ledger_refused = False
    except (ValueError, TypeError):
        v1_without_ledger_refused = True
    v1_ok = AurixSession.restore_state(
        copy.deepcopy(v1), ledger=ledger, transports=transports) is not None

    # 6. privacidade do snapshot
    blob = json.dumps(state).lower()
    privacy_clean = not any(w in blob for w in
                            ("password", "senha", "credential", "token"))
    result = {"thresholds": THRESHOLDS, "grants_exact": grants_exact,
     "revoked_kept": revoked_kept, "flush": flush,
     "spent_sent": spent_sent, "discover_top1": top1,
     "id_fresh": id_fresh, "mobile_completed": mob["completed"],
     "mobile_stopped_at": stopped["stopped_at"],
     "mobile_spent_stopped": mob_spent,
     "tamper_rejected": tamper_rejected, "tamper_cases": len(variants),
     "v1_without_ledger_refused": v1_without_ledger_refused,
     "v1_with_ledger_ok": v1_ok, "privacy_clean": privacy_clean,
     "external_attempts": attempts["n"],
     "ran_at": datetime.now(UTC).isoformat()}
    result["passed"] = (
        grants_exact >= 20 and revoked_kept == 5
        and flush == {"sent": 15, "dropped": 5, "retained": 0}
        and spent_sent == 15 and top1 >= 20 and id_fresh
        and mob["completed"] == 20 and stopped["stopped_at"] == 7
        and mob_spent == 7 and tamper_rejected >= 8
        and v1_without_ledger_refused and v1_ok and privacy_clean
        and attempts["n"] == 0)
    out = pathlib.Path(__file__).with_name(
        "results-session-restart-2026-12-14.json")
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
