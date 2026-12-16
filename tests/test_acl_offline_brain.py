"""ACL DTN/passivo + cerebro offline: estados, forjado, privacidade."""
from aurix.acl import (DTNNode, FixtureProvenanceVerifier,
                       PassiveReceiver, SecurityBoundary, make_bundle)
from aurix.content_index import ContentIndex
from aurix.offline_brain import Arm, OfflineBrain, PrivacySanitizer

FIX = FixtureProvenanceVerifier({"fonte": b"fixture"})


def _bundle(dest="*", body="conteudo publico"):
    return make_bundle(
        bundle_id="b-1", source="fonte", destination=dest,
        payload={"source": "fonte", "id": "d-1", "title": "T",
                 "body": body, "links": []},
        now=100, attest=FIX.attest)


def test_states_and_forged_never_applied():
    node = DTNNode("no-a", SecurityBoundary(FIX), index=ContentIndex())
    assert node.receive(_bundle(), now=100)["state"] == "aplicada"
    forged = _bundle(body="outro")
    forged["attestation"] = {"kind": "fixture", "value": "0" * 64}
    forged["bundle_id"] = "b-2"
    from aurix.acl import bundle_digest
    forged["digest"] = bundle_digest(forged)
    assert node.receive(forged, now=100)["state"] == "verificada"
    assert len(node.index) == 1


def test_no_verifier_fail_closed_and_passive_counts():
    node = DTNNode("no-a", SecurityBoundary(), index=ContentIndex())
    from aurix.acl import encode_frame
    counts = PassiveReceiver(node).receive_frames(
        [encode_frame(_bundle())], now=100)
    assert counts["verificada"] == 1 and counts["aplicada"] == 0


def test_sanitizer_redacts_and_blocks():
    s = PrivacySanitizer(private_terms=["SegredoX"])
    ok = s.sanitize("clima pessoa@exemplo.com SegredoX hoje")
    assert ok["allowed"] and "pessoa@" not in ok["query"]
    assert "SegredoX" not in ok["query"]
    assert not s.sanitize("clima senha=abc123")["allowed"]


def test_brain_offline_cache_and_online_learns():
    calls = []
    arm = Arm("busca", "online",
              lambda q: calls.append(q) or f"<p>{q} resposta</p>")
    brain = OfflineBrain(arms=[arm], online=False)
    assert brain.ask("vulcao magma", now=1)["status"] == \
        "sem_cache_offline" and calls == []
    brain.online = True
    assert brain.ask("vulcao magma", now=2)["status"] == "ok"
    brain.online = False
    assert brain.ask("magma vulcao", now=3)["status"] == "ok"
    assert len(calls) == 1
