"""Despinagem: revalidate_trust rebaixa e tira do indice; re-pin
promove de novo."""
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

from aurix.acl import make_bundle
from test_host import FIX, make


def doc(bid, body, created=1000):
    return make_bundle(
        bundle_id=bid, source="fonte", destination="no-a",
        payload={"source": "fonte", "id": "doc-0", "title": "Doc",
                 "body": body, "links": []},
        now=created, attest=FIX.attest)


def test_unpin_demotes_removes_and_repin_reapplies():
    host, _, _ = make()
    host.receive_bundle(doc("v1", "temaalfa temabeta"), now=1000)
    host.session.index.register(
        "fonte", "doc-m", title="Manual",
        body="manualtema manualalfa", links=[])
    assert host.ask("temaalfa temabeta", now=1000)["status"] == "ok"
    host.acl.boundary.verifier = None  # pin removido
    result = host.revalidate_trust(now=2000)
    assert result == {"demoted": 1, "removed_from_index": 1,
                      "kept": 0}
    assert host.acl.state_of("v1") == "verificada"
    assert host.ask("temaalfa temabeta", now=2000)["status"] != "ok"
    assert host.ask("manualtema manualalfa",
                    now=2000)["status"] == "ok"
    assert host.revalidate_trust(now=2100)["demoted"] == 0
    host.acl.boundary.verifier = FIX  # re-pin
    assert host.promote_pending(now=2200) == 1
    assert host.ask("temaalfa temabeta", now=2200)["status"] == "ok"
