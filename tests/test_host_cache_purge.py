"""Cache obsoleto: copia exata de revogado/despinado nao serve."""
import copy
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

from aurix.acl import SecurityBoundary, make_bundle
from aurix.host import AurixHost
from test_host import FIX, make


def bundle(bid, payload, created=1000):
    return make_bundle(bundle_id=bid, source="fonte",
                       destination="no-a", payload=payload,
                       now=created, attest=FIX.attest)


def test_revoke_and_unpin_purge_exact_cache_copy():
    host, _, _ = make()
    host.receive_bundle(bundle("v1", {
        "source": "fonte", "id": "doc-0", "title": "Doc",
        "body": "temaalfa temabeta", "links": []}), now=1000)
    host.brain.cache.learn(title="consulta", body="temaalfa temabeta",
                           source="braco-online:busca", now=1000)
    host.brain.cache.learn(title="manual", body="manualtema manualalfa",
                           source="manual", now=1000)
    snap = copy.deepcopy(host.snapshot_state())
    forged = bundle("t-forged", {
        "source": "fonte", "id": "doc-0", "title": "", "body": "",
        "links": [], "revoked": True}, created=1100)
    forged["attestation"] = {"kind": "fixture", "value": "0" * 64}
    host.receive_bundle(forged, now=1100)
    assert len(host.brain.cache) == 2  # forjado nao censura
    result = host.receive_bundle(bundle("t1", {
        "source": "fonte", "id": "doc-0", "title": "", "body": "",
        "links": [], "revoked": True}, created=1200), now=1200)
    assert result["state"] == "revogada"
    assert result["cache_purged"] == 1
    assert host.ask("temaalfa temabeta", now=1300)["status"] != "ok"
    assert host.ask("manualtema manualalfa",
                    now=1300)["status"] == "ok"
    # Restore despinado do snapshot pre-revogacao: nem indice nem
    # cache servem a aplicada que nao sobreviveu.
    restored = AurixHost.restore_state(
        snap, boundary=SecurityBoundary(None), now=1400,
        transports={})
    assert len(restored.brain.cache) == 1
    assert restored.ask("temaalfa temabeta",
                        now=1400)["status"] != "ok"


def test_online_arm_cannot_relearn_revoked_body():
    host, _, _ = make()
    host.receive_bundle(bundle("v1", {
        "source": "fonte", "id": "doc-0", "title": "Doc",
        "body": "temaalfa temabeta", "links": []}), now=1000)
    host.receive_bundle(bundle("t1", {
        "source": "fonte", "id": "doc-0", "title": "", "body": "",
        "links": [], "revoked": True}, created=1100), now=1100)
    host.brain.arms[0].handler = lambda q: "<p>temaalfa temabeta</p>"
    host.set_online(True)
    result = host.ask("temaalfa temabeta", now=1200)
    assert result["status"] == "bloqueado_revogado"
    # Pergunta contendo o retirado nem sai p/ o braco.
    assert result["answer"] is None and result["outbound"] is False
    assert len(host.brain.cache) == 0
    assert not any(source == "aprendido"
                   for source, _ in host.session.index._entries)


def test_arm_variant_of_revoked_body_cannot_relearn():
    host, _, arm = make()
    body = "temaalfa temabeta texto completo detalhado"
    host.receive_bundle(bundle("v1", {
        "source": "fonte", "id": "doc-0", "title": "Doc",
        "body": body, "links": []}), now=1000)
    host.receive_bundle(bundle("t1", {
        "source": "fonte", "id": "doc-0", "title": "", "body": "",
        "links": [], "revoked": True}, created=1100), now=1100)
    arm.handler = lambda q: f"<p>resumo {body.upper()} fim</p>"
    host.set_online(True)
    result = host.ask("temaalfa temabeta", now=1200)
    assert result["status"] == "bloqueado_revogado"
    assert result["outbound"] and len(host.brain.cache) == 0
    assert not any(s == "aprendido"
                   for s, _ in host.session.index._entries)


def test_restore_purges_learned_variant_of_superseded_body():
    host, _, _ = make()
    body = "temaalfa temabeta texto completo detalhado"
    host.receive_bundle(bundle("v1", {
        "source": "fonte", "id": "doc-0", "title": "Doc",
        "body": body, "links": []}), now=1000)
    host.session.index.register("aprendido", "doc-x", title="q",
                                body=f"resumo {body} fim", links=[])
    host.receive_bundle(bundle("v2", {
        "source": "fonte", "id": "doc-0", "title": "Doc novo",
        "body": "novotema novoalfa", "links": []}, created=1100),
        now=1100)
    restored = AurixHost.restore_state(
        copy.deepcopy(host.snapshot_state()),
        boundary=SecurityBoundary(FIX), now=1200, transports={})
    assert not any(s == "aprendido"
                   for s, _ in restored.session.index._entries)
    assert restored.ask("temaalfa temabeta",
                        now=1200)["status"] != "ok"
    assert restored.ask("novotema novoalfa",
                        now=1200)["status"] == "ok"


def test_retired_body_does_not_leave_via_ask_pending_or_flush():
    host, _, arm = make()
    body = "temaalfa temabeta texto completo detalhado"
    variant = f"resumo {body} fim"
    sent = []
    arm.handler = lambda q: sent.append(q) or "<p>resposta legitima</p>"
    host.receive_bundle(bundle("v1", {
        "source": "fonte", "id": "doc-0", "title": "Doc",
        "body": body, "links": []}), now=1000)
    host.brain.pending.extend([variant, "pergunta legitima xyzq"])
    host.receive_bundle(bundle("t1", {
        "source": "fonte", "id": "doc-0", "title": "", "body": "",
        "links": [], "revoked": True}, created=1100), now=1100)
    assert host.brain.pending == ["pergunta legitima xyzq"]
    result = host.ask(variant, now=1200)  # offline: nao enfileira
    assert result["status"] == "bloqueado_revogado"
    assert not result["outbound"]
    assert host.brain.pending == ["pergunta legitima xyzq"]
    host.set_online(True)
    result = host.ask(variant, now=1300)  # online: nao sai
    assert result["status"] == "bloqueado_revogado" and sent == []
    flushed = host.flush(now=1400)
    assert flushed["brain"] == ["ok"]
    assert sent == ["pergunta legitima xyzq"]
    assert not any("temaalfa" in q for q in host.brain.outbound)


def test_retired_body_does_not_leave_via_consult_or_outbox():
    host, calls, _ = make()
    body = "temaalfa temabeta texto completo detalhado"
    task = {"contexto": [f"resumo {body} fim"]}
    host.receive_bundle(bundle("v1", {
        "source": "fonte", "id": "doc-0", "title": "Doc",
        "body": body, "links": []}), now=1000)
    host.consult("agente-0", task, grant_id="root", now=1001,
                 message_id="q-ret")  # offline, pre-retirada
    host.consult("agente-0", "legitima xyzq", grant_id="root",
                 now=1002, message_id="q-leg")
    host.receive_bundle(bundle("t1", {
        "source": "fonte", "id": "doc-0", "title": "", "body": "",
        "links": [], "revoked": True}, created=1100), now=1100)
    assert "temaalfa" not in host.session.outbox.export_json()
    assert host.consult("agente-0", task, grant_id="root", now=1200,
                        message_id="q-ret")["status"] \
        == "bloqueado_revogado"  # replay nao volta
    host.set_online(True)
    budget = host.session.ledger.remaining("root")
    assert host.consult("agente-0", task, grant_id="root", now=1300,
                        message_id="q-on")["status"] \
        == "bloqueado_revogado"
    assert calls == []
    assert host.session.ledger.remaining("root") == budget
    flushed = host.flush(now=1400)
    assert flushed["session"]["sent"] == 1 and calls == ["q-leg"]
