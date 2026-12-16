"""Delegacao atenuada + fila offline + plano mobile + superficie.

Gate fixado ANTES de implementar (2026-12-14). PASSOU iff:
1. Atenuacao: 20 cadeias validas (profundidade<=4) gastam no escopo;
   12 tentativas de ampliar (escopo/orcamento/prazo/profundidade,
   ciclo de titular, pai desconhecido) rejeitadas sem mutacao.
   Raiz so nasce de escopos autorizados pelo usuario.
2. Revogacao/prazo/orcamento: revogar o meio recusa 10 descendentes,
   5 expirados e 5 estouros recusados, 5 irmaos nao afetados ok.
3. Fila offline: 20 enfileiradas, flush offline envia 0 e retem 20;
   ao voltar, revalida na hora do envio (revogadas/expiradas caem,
   validas saem FIFO correlacionadas, orcamento so gasta no sucesso);
   5 duplicadas recusadas, 6 com credencial/privado recusadas antes
   da fila, export/import roundtrip + 6 adulterados atomicos.
4. Plano mobile: plano valido 20 passos/5 apps executa 20; 6 planos
   com 1 passo proibido/sensivel sem confirmacao/fora da plataforma
   executam 0 (preflight); revogar permissao no meio para em 7/20;
   auditoria sem texto digitado.
5. Superficie: status (sem payload) publicado no indice, busca sem
   acento top-1, aberto na EmbeddedSurface, snapshot/restore ok.
Externas==0. Fixtures locais; sem servico/aparelho real, sem claim
de interoperabilidade; termos/autoridade do usuario antes de tudo.
"""
from __future__ import annotations
import json
import os
import pathlib
import socket
import sys
from datetime import UTC, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ["AURIX_OFFLINE"] = "1"
THRESHOLDS = {"external_attempts_max": 0, "chains_ok_min": 20,
 "widening_rejected_min": 12, "cascade_refused_min": 10,
 "expiry_budget_refused_min": 10, "siblings_ok_min": 5,
 "outbox_queued": 20, "dedup_rejected_min": 5,
 "privacy_rejected_min": 6, "tamper_rejected_min": 6,
 "plan_steps_ok_min": 20, "plan_preflight_cases": 6,
 "plan_stop_at": 7, "fixed_before_running": "2026-12-14"}

def main():
    attempts = {"n": 0}
    def blocked(*a, **k):
        attempts["n"] += 1
        raise AssertionError("external network")
    socket.create_connection = socket.getaddrinfo = blocked
    socket.socket.connect = blocked
    from aurix.agent_protocol import AgentMessage
    from aurix.content_index import ContentIndex
    from aurix.delegation import DelegationLedger, OfflineOutbox, publish_status
    from aurix.mobile import MobileAction, MobileSession, SimulatedDevice
    from aurix.peerweb import EmbeddedSurface

    # 1. atenuacao
    led = DelegationLedger(user_scopes={"consult", "discover", "operate"},
                           max_depth=4)
    chains_ok = 0
    for i in range(20):
        root = led.issue_root(f"root-{i}", holder="aurix",
                              scopes={"consult", "discover"},
                              budget=100, expires_at=1000)
        cur = root
        for d in range(1, 5):
            cur = led.delegate(f"c{i}-{d}", parent_id=cur.grant_id,
                               holder=f"agent-{i}-{d}",
                               scopes={"consult"}, budget=50,
                               expires_at=900)
        led.spend(cur.grant_id, scope="consult", amount=10, now=10)
        chains_ok += 1
    widening = 0
    led.issue_root("base", holder="aurix",
                          scopes={"consult"}, budget=40, expires_at=500)
    tries = [
        dict(scopes={"consult", "operate"}, budget=10, expires_at=400),
        dict(scopes={"consult"}, budget=41, expires_at=400),
        dict(scopes={"consult"}, budget=10, expires_at=501),
        dict(scopes=set(), budget=10, expires_at=400),
        dict(scopes={"consult"}, budget=0, expires_at=400),
        dict(scopes={"consult"}, budget=10, expires_at=400,
             holder="aurix"),  # ciclo de titular
    ]
    for j, kw in enumerate(tries):
        kw.setdefault("holder", f"sub-{j}")
        try:
            led.delegate(f"bad-{j}", parent_id="base", **kw)
        except (ValueError, PermissionError):
            widening += 1
    for j in range(3):  # pai desconhecido / raiz fora do usuario / dup id
        try:
            if j == 0:
                led.delegate("bad-x", parent_id="nope", holder="h",
                             scopes={"consult"}, budget=1, expires_at=1)
            elif j == 1:
                led.issue_root("bad-y", holder="aurix",
                               scopes={"admin"}, budget=1, expires_at=1)
            else:
                led.issue_root("base", holder="aurix",
                               scopes={"consult"}, budget=1, expires_at=1)
        except (ValueError, PermissionError):
            widening += 1
    # profundidade: cadeia de 4 ja no limite, 5o nivel recusado x3
    for i in range(3):
        try:
            led.delegate(f"deep-{i}", parent_id=f"c{i}-4",
                         holder=f"deep-h{i}", scopes={"consult"},
                         budget=1, expires_at=800)
        except (ValueError, PermissionError):
            widening += 1
    assert led.get("bad-0") is None and led.remaining("base") == 40

    # 2. revogacao em cascata / prazo / orcamento / irmaos
    led2 = DelegationLedger(user_scopes={"consult"}, max_depth=4)
    led2.issue_root("r", holder="aurix", scopes={"consult"},
                    budget=1000, expires_at=100)
    led2.delegate("mid", parent_id="r", holder="mid-h",
                  scopes={"consult"}, budget=500, expires_at=100)
    for i in range(10):
        led2.delegate(f"leaf-{i}", parent_id="mid", holder=f"leaf-h{i}",
                      scopes={"consult"}, budget=10, expires_at=100)
    for i in range(5):
        led2.delegate(f"sib-{i}", parent_id="r", holder=f"sib-h{i}",
                      scopes={"consult"}, budget=10, expires_at=100)
    led2.revoke("mid")
    cascade = 0
    for i in range(10):
        try:
            led2.spend(f"leaf-{i}", scope="consult", amount=1, now=1)
        except PermissionError:
            cascade += 1
    siblings = sum(1 for i in range(5)
                   if led2.spend(f"sib-{i}", scope="consult",
                                 amount=1, now=1) is None)
    expiry_budget = 0
    for i in range(5):
        for now, amount in ((101, 1), (1, 999)):
            try:
                led2.spend(f"sib-{i}", scope="consult",
                           amount=amount, now=now)
            except PermissionError:
                expiry_budget += 1

    # 3. fila offline com revalidacao no envio
    led3 = DelegationLedger(user_scopes={"consult"}, max_depth=2)
    led3.issue_root("oroot", holder="aurix", scopes={"consult"},
                    budget=100, expires_at=100)
    led3.delegate("ok-g", parent_id="oroot", holder="ok-h",
                  scopes={"consult"}, budget=50, expires_at=100)
    led3.delegate("rev-g", parent_id="oroot", holder="rev-h",
                  scopes={"consult"}, budget=50, expires_at=100)
    box = OfflineOutbox(capacity=100)
    def msg(i, grant):
        return AgentMessage(message_id=f"m-{i}", sender="aurix",
                            recipient="peer-1", kind="task",
                            scope="consult", payload={"task": f"tarefa {i}"})
    for i in range(20):
        box.enqueue(msg(i, "ok-g" if i < 14 else "rev-g"),
                    grant_id="ok-g" if i < 14 else "rev-g", now=1)
    sent = []
    def transport(m):
        sent.append(m.message_id)
        return AgentMessage(message_id=m.message_id + "-reply",
                            sender="peer-1", recipient="aurix",
                            kind="result", scope="consult",
                            payload={"ok": True},
                            correlation_id=m.message_id)
    offline_flush = box.flush(transport, ledger=led3, now=2, online=False)
    assert offline_flush == {"sent": 0, "dropped": 0, "retained": 20}
    assert sent == [] and len(box) == 20
    dedup = 0
    for i in range(5):
        try:
            box.enqueue(msg(i, "ok-g"), grant_id="ok-g", now=2)
        except ValueError:
            dedup += 1
    privacy = 0
    for payload in ({"api_key": "x"}, {"nested": {"password": "x"}},
                    {"task": "sk-" + "a" * 24}, {"email": "a@b.c"},
                    {"token": "x"}, {"task": "Bearer " + "b" * 24}):
        try:
            box.enqueue(AgentMessage(
                message_id="priv", sender="aurix", recipient="peer-1",
                kind="task", scope="consult", payload=payload),
                grant_id="ok-g", now=2)
        except ValueError:
            privacy += 1
    exported = box.export_json()
    box2 = OfflineOutbox(capacity=100)
    roundtrip = box2.import_json(exported, ledger=led3)
    tamper = 0
    for raw in ("{", "[]", exported.replace('"version":1', '"version":2'),
                exported.replace("m-0", "m-1", 1),
                exported.replace("ok-g", "nope-g"),
                exported.replace('"consult"', '"admin"', 1)):
        fresh = OfflineOutbox(capacity=100)
        try:
            fresh.import_json(raw, ledger=led3)
        except (ValueError, PermissionError):
            tamper += 1
            assert len(fresh) == 0
    led3.revoke("rev-g")  # revogado DEPOIS de enfileirar: nao sai
    online_flush = box.flush(transport, ledger=led3, now=3, online=True)
    fifo_ok = sent == [f"m-{i}" for i in range(14)]
    assert online_flush == {"sent": 14, "dropped": 6, "retained": 0}
    assert led3.remaining("ok-g") == 50 - 14  # 1 por envio com sucesso

    # 4. plano mobile: preflight tudo-ou-nada + parada na revogacao
    apps = [f"app-{i}" for i in range(5)]
    def session():
        dev = SimulatedDevice("android", apps)
        return dev, MobileSession(
            dev, permissions={"accessibility", "overlay"},
            authorized_apps=set(apps), authorized_scopes={"operate"})
    dev, ses = session()
    plan = [MobileAction("open_app" if i % 4 == 0 else "tap",
                         apps[i % 5], target=f"item-{i}",
                         text="segredo-digitado" if i == 3 else "")
            for i in range(20)]
    done = ses.execute_plan(plan)
    plan_ok = done["completed"] if done["completed"] == 20 else 0
    assert dev.executed == 20
    assert "segredo-digitado" not in json.dumps(ses.audit_log)
    bad_plans = [
        [MobileAction("tap", apps[0]), MobileAction(
            "type_text", apps[1], target="senha")],
        [MobileAction("tap", apps[0]), MobileAction(
            "tap", apps[1], target="captcha")],
        [MobileAction("tap", apps[0]), MobileAction(
            "tap", apps[1], sensitive=True)],
        [MobileAction("tap", apps[0]), MobileAction(
            "run_shortcut", apps[1])],
        [MobileAction("tap", apps[0]), MobileAction("tap", "app-x")],
        [MobileAction("tap", apps[0]), MobileAction(
            "type_text", apps[1], text="sk-" + "a" * 24)],
    ]
    preflight = 0
    for bad in bad_plans:
        dev_b, ses_b = session()
        if "app-x" in [a.app for a in bad]:
            ses_b.device.apps.append("app-x")  # instalado, nao autorizado
        try:
            ses_b.execute_plan(bad)
        except PermissionError:
            preflight += 1
            assert dev_b.executed == 0
    dev_c, ses_c = session()
    def revoke_at_7(index, action):
        if index == 7:
            ses_c.permissions.discard("accessibility")
    stopped = ses_c.execute_plan(plan, before_step=revoke_at_7)
    assert stopped["completed"] == 7 and dev_c.executed == 7
    assert stopped["stopped_at"] == 7 and stopped["reason"]

    # 5. superficie: status sem payload, busca sem acento, snapshot
    index = ContentIndex()
    publish_status(index, ledger=led3, outbox=box2)
    hits = index.search("delegacao fila offline")
    surface = EmbeddedSurface.from_index(index, host="aegis")
    opened = surface.open(hits[0]["source"] + "--" + hits[0]["id"])
    snap = surface.snapshot()
    surface2 = EmbeddedSurface.from_index(index, host="aegis")
    surface2.restore(snap)
    surface_ok = bool(hits) and "deleg" in opened.content.lower() \
        and surface2.current is not None \
        and "tarefa 0" not in index.get(
            hits[0]["source"], hits[0]["id"])["body"]

    result = {"thresholds": THRESHOLDS, "chains_ok": chains_ok,
     "widening_rejected": widening, "cascade_refused": cascade,
     "expiry_budget_refused": expiry_budget, "siblings_ok": siblings,
     "outbox_offline_retained": offline_flush["retained"],
     "outbox_sent": online_flush["sent"],
     "outbox_dropped": online_flush["dropped"], "fifo_ok": fifo_ok,
     "dedup_rejected": dedup, "privacy_rejected": privacy,
     "roundtrip": roundtrip, "tamper_rejected": tamper,
     "plan_steps_ok": plan_ok, "plan_preflight_refused": preflight,
     "plan_stopped_at": stopped["completed"], "surface_ok": surface_ok,
     "external_attempts": attempts["n"],
     "ran_at": datetime.now(UTC).isoformat()}
    result["passed"] = (
        chains_ok >= 20 and widening >= 12 and cascade >= 10
        and expiry_budget >= 10 and siblings >= 5 and fifo_ok
        and dedup >= 5 and privacy >= 6 and roundtrip == 20
        and tamper >= 6 and plan_ok >= 20 and preflight == 6
        and stopped["completed"] == 7 and surface_ok
        and attempts["n"] == 0)
    out = pathlib.Path(__file__).with_name(
        "results-delegation-outbox-2026-12-14.json")
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False))
    assert result["passed"], "gate FAILED"

if __name__ == "__main__":
    main()
