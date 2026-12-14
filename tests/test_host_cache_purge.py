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
    assert result["answer"] is None and result["outbound"] is True
    assert len(host.brain.cache) == 0
    assert not any(source == "aprendido"
                   for source, _ in host.session.index._entries)
