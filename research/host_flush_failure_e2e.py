"""Gate pre-registrado ANTES de implementar (2026-12-14): flush do
host com falha parcial (transporte/braco), so fixtures locais.

Limiares: 20 consultas enfileiradas (15 root + 5 revogavel) + 20
perguntas pendentes; revoga revogavel; flush online 1 com
transporte falhando 5 e braco falhando 5 -> sessao sent10/
dropped5/retained5, cerebro ok15/erro_braco5/pending5, sem excecao
propagada; restart offline flush envia 0; flush 2 -> sent5 +
cerebro ok5/pending0; sucessos transporte 15 exatos (tentativas
20), braco sucessos 20 (tentativas 25), orcamento gasto 15;
replay das 15 executadas duplicado 15 transporte novo 0; cerebro
offline 20/20 depois; 10 sensiveis 0 enfileiradas; externas 0.
Sem credencial/privado/download/API paga/AGPL; fixture != servico.
"""
import copy

from host_cycle_fixture import (block_sockets, finish, make_host,
                                restore_host)

block_sockets()
TH = {"flush1_session_sent": 10, "flush1_session_dropped": 5,
      "flush1_session_retained": 5, "flush1_brain_ok": 15,
      "flush1_brain_error": 5, "flush1_brain_pending": 5,
      "offline_flush_sent_max": 0, "flush2_session_sent": 5,
      "flush2_brain_ok": 5, "pending_final_max": 0,
      "transport_success": 15, "transport_attempts": 20,
      "arm_success": 20, "arm_attempts": 25, "budget_spent": 15,
      "replay_duplicate": 15, "replay_transport_max": 0,
      "brain_offline_after": 20, "sensitive_queued_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def main():
    out = {"gate": "host_flush_partial_failure"}
    calls, arm_calls = [], []
    failed_once = set()

    def arm_fn(query):
        arm_calls.append(query)
        if query.startswith("falha") and query not in failed_once:
            failed_once.add(query)
            raise RuntimeError("fixture arm failure")
        return f"<p>{query} resposta</p>"

    host, _ = make_host(calls=calls, arm_fn=arm_fn)
    # Transporte falha 1x nos ids falha-* (handler via calls: o
    # fixture registra e responde ok; falha injetada abaixo).
    original = host.session.transports["agente-0"]
    transport_failed = set()

    def flaky(message):
        if message.message_id.startswith("falha-") \
                and message.message_id not in transport_failed:
            transport_failed.add(message.message_id)
            calls.append(message.message_id)
            raise RuntimeError("fixture transport failure")
        return original(message)

    host.session.transports["agente-0"] = flaky
    host.session._client.transports["agente-0"] = flaky
    for i in range(10):
        assert host.consult("agente-0", f"tarefa{i}", grant_id="root",
                            now=1000, message_id=f"ok-{i}")["status"] \
            == "queued"
    for i in range(5):
        assert host.consult("agente-0", f"tarefaf{i}",
                            grant_id="root", now=1000,
                            message_id=f"falha-{i}")["status"] \
            == "queued"
        assert host.consult("agente-0", f"tarefar{i}",
                            grant_id="revogavel", now=1000,
                            message_id=f"rev-{i}")["status"] == "queued"
        assert host.ask(f"falha{i} rio{i}", now=1000)["status"] \
            == "sem_cache_offline"
    for i in range(15):
        assert host.ask(f"pergunta{i} lago{i}", now=1000)["status"] \
            == "sem_cache_offline"
    host.session.ledger.revoke("revogavel")
    host.set_online(True)
    first = host.flush(now=1001)
    out["flush1_session_sent"] = first["session"]["sent"]
    out["flush1_session_dropped"] = first["session"]["dropped"]
    out["flush1_session_retained"] = first["session"]["retained"]
    out["flush1_brain_ok"] = first["brain"].count("ok")
    out["flush1_brain_error"] = first["brain"].count("erro_braco")
    out["flush1_brain_pending"] = len(host.brain.pending)

    calls2 = []
    restored, _ = restore_host(copy.deepcopy(host.snapshot_state()),
                               calls=calls2, arm_fn=arm_fn, now=2000)
    assert restored.online is False
    offline = restored.flush(now=2001)
    out["offline_flush_sent_max"] = offline["session"]["sent"]
    restored.set_online(True)
    second = restored.flush(now=2002)
    out["flush2_session_sent"] = second["session"]["sent"]
    out["flush2_brain_ok"] = second["brain"].count("ok")
    out["pending_final_max"] = len(restored.brain.pending)
    out["transport_attempts"] = len(calls) + len(calls2)
    out["transport_success"] = out["transport_attempts"] - 5
    out["arm_attempts"] = len(arm_calls)
    out["arm_success"] = out["arm_attempts"] - 5
    out["budget_spent"] = 1000 - restored.session.ledger.remaining(
        "root")
    before = len(calls2)
    replay = 0
    for i in range(10):
        replay += restored.consult(
            "agente-0", f"tarefa{i}", grant_id="root", now=2003,
            message_id=f"ok-{i}")["duplicate"]
    for i in range(5):
        replay += restored.consult(
            "agente-0", f"tarefaf{i}", grant_id="root", now=2003,
            message_id=f"falha-{i}")["duplicate"]
    out["replay_duplicate"] = replay
    out["replay_transport_max"] = len(calls2) - before
    restored.set_online(False)
    out["brain_offline_after"] = sum(
        restored.ask(f"lago{i} pergunta{i}", now=2004)["status"]
        == "ok" for i in range(15)) + sum(
        restored.ask(f"rio{i} falha{i}", now=2004)["status"] == "ok"
        for i in range(5))
    before = len(restored.brain.pending)
    for i in range(10):
        assert restored.ask(f"rio senha=segredofixture{i}",
                            now=2005)["status"] \
            == "bloqueado_privacidade"
    out["sensitive_queued_max"] = len(restored.brain.pending) - before
    finish(out, TH, "results-host-flush-failure-2026-12-14.json",
           "fixtures; falha parcial retida p/ retry, revogada "
           "descartada, sucesso nao reexecuta; sem servico/"
           "credencial/download/API paga/AGPL")


if __name__ == "__main__":
    main()
