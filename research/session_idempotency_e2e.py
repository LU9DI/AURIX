"""Idempotencia sessao/protocolo/celular/offline + snapshot v3.

Gate fixado ANTES de implementar (2026-12-14). PASSOU iff:
1. Protocolo: 20 consultas online repetidas (mesmo message_id+payload)
   executam transporte 20x no total e gastam 20; replay devolve cache.
   Mesmo id com payload/agente diferente: 10/10 recusados pre-transporte.
2. Offline: 20 enfileiradas repetidas nao duplicam fila/gasto; apos
   flush 20 enviadas, replay devolve resultado sem reenviar/gastar.
   Transporte que falha apos handler: retry entrega cache do no,
   handler 1x por id, gasto 1x.
3. Celular: plano 20 passos com plan_id repetido executa/gasta 20 no
   total; mesmo plan_id com acoes diferentes recusado; revogacao no
   meio para em 7 e gasta so passos executados (7).
4. Restart snapshot v3 (checksum): replay consulta/plano apos restore
   nao reexecuta/gasta; 8 adulteracoes (troca de ledger valido, fila,
   diretorio, indice, contador, cache, plano, checksum) rejeitadas;
   v2/v1 compativeis como antes.
5. Privacidade: cache/snapshot sem credencial; externas==0.
Fixtures locais; sem servico/aparelho real, sem claim externo.
Substitui os casos de replay-recusado (agent_protocol_e2e) e de
versao/tamper v2 (session_e2e/session_restart_e2e), que mediam a
semantica anterior; os resultados historicos daqueles gates ficam
como registrados, sem reescrita.
Checksum sem chave = integridade acidental/adulteracao ingenua, nao
autenticacao contra atacante que recalcula.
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
THRESHOLDS = {"online_once": 20, "conflict_refused_min": 10,
 "offline_once": 20, "plan_steps": 20, "plan_stop_at": 7,
 "tamper_rejected_min": 8, "external_attempts_max": 0,
 "fixed_before_running": "2026-12-14"}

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

    directory, transports, calls = AgentDirectory(), {}, {"n": 0}
    for i in range(20):
        card = AgentCard(agent_id=f"agente-{i}", label="local",
                         capabilities=[f"tema{i}"],
                         description=f"Especialista numero {i}")
        directory.register(card)
        node = LocalAgentNode(card, lambda m, i=i: {"resposta": f"ok {i}"})
        def counting(m, node=node):
            calls["n"] += 1
            return node.handle(m)
        transports[card.agent_id] = counting
    ledger = DelegationLedger(user_scopes={"consult", "operate"})
    ledger.issue_root("root", holder="aurix",
                      scopes={"consult", "operate"}, budget=1000,
                      expires_at=1000)
    apps = [f"app-{i}" for i in range(5)]
    def make_mobile():
        return MobileSession(SimulatedDevice("android", apps),
            permissions={"accessibility", "overlay"},
            authorized_apps=set(apps), authorized_scopes={"operate"})
    mobile = make_mobile()
    session = AurixSession(directory=directory, ledger=ledger,
                           index=ContentIndex(), transports=transports,
                           mobile=mobile, host="aurix")
    # 1 online idempotente + conflitos
    for i in range(20):
        r = session.consult(f"agente-{i}", f"t{i}", grant_id="root",
                            now=10, message_id=f"on-{i}")
        assert r["status"] == "ok" and not r.get("duplicate")
        d = session.consult(f"agente-{i}", f"t{i}", grant_id="root",
                            now=11, message_id=f"on-{i}")
        assert d["status"] == "ok" and d["duplicate"] and \
            d["payload"] == r["payload"]
    assert calls["n"] == 20 and ledger.remaining("root") == 980
    conflicts = 0
    for i in range(10):
        try:
            session.consult(f"agente-{i}", "OUTRO", grant_id="root",
                            now=11, message_id=f"on-{i}")
        except ValueError:
            conflicts += 1
    assert conflicts == 10 and calls["n"] == 20
    # 2 offline idempotente
    for i in range(20):
        for _ in range(2):
            q = session.consult(f"agente-{i}", f"off{i}",
                                grant_id="root", now=20, online=False,
                                message_id=f"off-{i}")
            assert q["status"] == "queued"
    assert len(session.outbox) == 20 and ledger.remaining("root") == 980
    assert session.flush(now=21) == {"sent": 20, "dropped": 0,
                                     "retained": 0}
    assert calls["n"] == 40 and ledger.remaining("root") == 960
    for i in range(20):  # replay pos-flush: cache, sem reenviar
        d = session.consult(f"agente-{i}", f"off{i}", grant_id="root",
                            now=22, message_id=f"off-{i}")
        assert d["status"] == "ok" and d["duplicate"]
    assert calls["n"] == 40 and ledger.remaining("root") == 960
    # transporte falha apos handler -> retry usa cache do no
    flaky = {"fail": True, "handler": 0}
    card = AgentCard(agent_id="agente-x", label="local",
                     capabilities=["x"], description="Instavel")
    directory.register(card)
    def handler(m):
        flaky["handler"] += 1
        return {"resposta": "x"}
    node_x = LocalAgentNode(card, handler)
    def flaky_transport(m):
        reply = node_x.handle(m)
        if flaky["fail"]:
            flaky["fail"] = False
            raise ConnectionError("caiu")
        return reply
    session.transports["agente-x"] = flaky_transport
    session._client.transports["agente-x"] = flaky_transport
    try:
        session.consult("agente-x", "oi", grant_id="root", now=23,
                        message_id="flaky-1")
        assert False
    except ConnectionError:
        pass
    assert ledger.remaining("root") == 960  # sem gasto na falha
    r = session.consult("agente-x", "oi", grant_id="root", now=24,
                        message_id="flaky-1")
    assert r["status"] == "ok" and flaky["handler"] == 1
    assert ledger.remaining("root") == 959
    # 3 celular idempotente + revogacao gasta so executado
    plan = [MobileAction("tap", apps[i % 5], target=f"i{i}")
            for i in range(20)]
    p1 = session.run_mobile_plan(plan, grant_id="root", now=30,
                                 plan_id="plano-1")
    p2 = session.run_mobile_plan(plan, grant_id="root", now=31,
                                 plan_id="plano-1")
    assert p1["completed"] == 20 and p2["completed"] == 20 and \
        p2["duplicate"] and mobile.device.executed == 20
    assert ledger.remaining("root") == 939
    try:
        session.run_mobile_plan(plan[:5], grant_id="root", now=31,
                                plan_id="plano-1")
        assert False
    except ValueError:
        pass
    ledger.delegate("sub", parent_id="root", holder="sub",
                    scopes={"operate"}, budget=50, expires_at=900)
    def revoke(index, action):
        if index == 7:
            ledger.revoke("sub")
    p3 = session.run_mobile_plan(plan, grant_id="sub", now=32,
                                 plan_id="plano-2", before_step=revoke)
    assert p3["completed"] == 7 and p3["stopped_at"] == 7
    assert ledger.remaining("sub") == 43  # so 7 executados
    # 4 snapshot v3 + replay pos-restart + adulteracao
    state = session.snapshot_state()
    assert state["version"] == 3 and "checksum" in state
    mobile2 = make_mobile()
    restored = AurixSession.restore_state(
        copy.deepcopy(state), transports=transports, mobile=mobile2)
    before = calls["n"]
    d = restored.consult("agente-0", "t0", grant_id="root", now=40,
                         message_id="on-0")
    assert d["duplicate"] and calls["n"] == before
    assert restored.ledger.remaining("root") == 939
    p = restored.run_mobile_plan(plan, grant_id="root", now=40,
                                 plan_id="plano-1")
    assert p["duplicate"] and mobile2.device.executed == 0
    assert restored.ledger.remaining("root") == 939
    other = DelegationLedger(user_scopes={"consult", "operate"})
    other.issue_root("root", holder="aurix",
                     scopes={"consult", "operate"}, budget=9999,
                     expires_at=9999)
    tampers = []
    for key, val in [("ledger", other.export_json()),
                     ("outbox", '{"version":1,"kind":"aurix-offline-outbox","items":[{"message":{},"grant_id":"root"}]}'),
                     ("directory", "[]"), ("index_frames", []),
                     ("counter", 999), ("seen", []), ("plans", []),
                     ("checksum", "0" * 64)]:
        bad = copy.deepcopy(state)
        bad[key] = val
        tampers.append(bad)
    rejected = 0
    for bad in tampers:
        try:
            AurixSession.restore_state(bad, transports=transports)
        except Exception:
            rejected += 1
    assert rejected == 8, rejected
    # compat v2/v1
    v2 = {k: state[k] for k in ("version", "kind", "directory",
          "index_frames", "outbox", "ledger", "counter")}
    v2["version"] = 2
    assert AurixSession.restore_state(v2, transports={}) is not None
    v1 = {k: v2[k] for k in ("kind", "directory", "index_frames",
                             "outbox")}
    v1["version"] = 1
    assert AurixSession.restore_state(
        v1, ledger=other, transports={}) is not None
    blob = json.dumps(state)
    assert "api_key" not in blob and "password" not in blob
    result = {"online_once": 20, "conflict_refused": conflicts,
              "offline_once": 20, "handler_once": flaky["handler"],
              "plan_steps": 20, "plan_stop_at": 7,
              "tamper_rejected": rejected,
              "external_attempts": attempts["n"],
              "thresholds": THRESHOLDS, "passed": True,
              "ran_at": datetime.now(UTC).isoformat()}
    out = pathlib.Path(__file__).with_name(
        "results-session-idempotency-2026-12-14.json")
    out.write_text(json.dumps(result, sort_keys=True))
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
