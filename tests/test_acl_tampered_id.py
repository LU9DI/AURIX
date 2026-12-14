"""E2: adulterado com id ja aplicado e rejeitado, nao duplicado."""
import copy

from aurix.acl import (DTNNode, FixtureProvenanceVerifier,
                       SecurityBoundary, make_bundle)

FIX = FixtureProvenanceVerifier({"fonte": b"fixture-test"})


def _bundle(i=0, destination="no-a"):
    return make_bundle(
        bundle_id=f"b-{i}", source="fonte", destination=destination,
        payload={"source": "fonte", "id": f"d-{i}", "title": "Doc",
                 "body": "corpo original", "links": []},
        now=1000, attest=FIX.attest)


def _node(name="no-a"):
    applied = []
    node = DTNNode(name, SecurityBoundary(FIX),
                   sink=lambda p: applied.append(p["id"]) or True)
    return node, applied


def test_tampered_same_id_rejected_not_duplicate():
    node, applied = _node()
    item = _bundle()
    assert node.receive(item, now=1000)["state"] == "aplicada"
    for mutate in (
            lambda x: x["payload"].update(body="adulterado"),
            lambda x: x.update(destination="no-outro"),
            lambda x: x.update(attestation={
                "kind": "fixture", "value": "0" * 64}),
            lambda x: x["payload"].update(token="fixture")):
        bad = copy.deepcopy(item)
        mutate(bad)
        result = node.receive(bad, now=1001)
        assert result["state"] == "rejeitada"
        assert not result["duplicate"]
    assert node.state_of("b-0") == "aplicada"
    assert applied == ["d-0"]


def test_exact_duplicate_and_expired_replay_classification():
    node, applied = _node()
    item = _bundle()
    node.receive(item, now=1000)
    dup = node.receive(copy.deepcopy(item), now=1001)
    assert dup["duplicate"] and dup["state"] == "aplicada"
    expired = node.receive(copy.deepcopy(item), now=1000 + 86401)
    assert expired["state"] == "expirada"
    assert not expired["duplicate"]
    assert applied == ["d-0"]


def test_poison_new_id_does_not_block_legitimate():
    node, applied = _node()
    bad = _bundle()
    bad["payload"]["body"] = "veneno"
    assert node.receive(bad, now=1000)["state"] == "rejeitada"
    assert node.receive(_bundle(), now=1001)["state"] == "aplicada"
    assert applied == ["d-0"]


def test_attested_copy_promotes_unattested_record_once():
    node, applied = _node()
    bare = _bundle()
    bare["attestation"] = None
    assert node.receive(bare, now=1000)["state"] == "verificada"
    promoted = node.receive(_bundle(), now=1001)
    assert promoted["state"] == "aplicada"
    assert not promoted["duplicate"]
    assert node.receive(_bundle(), now=1002)["duplicate"]
    assert applied == ["d-0"]


def test_contact_promotes_unattested_record():
    dst, applied = _node("no-a")
    bare = _bundle()
    bare["attestation"] = None
    dst.receive(bare, now=1000)
    src, _ = _node("no-b")
    src.receive(_bundle(), now=1000)  # custodia, nao aplica
    assert src.state_of("b-0") == "confiavel"
    src.contact(dst, now=1001)
    assert dst.state_of("b-0") == "aplicada"
    assert applied == ["d-0"]
    assert src.contact(dst, now=1002) == {"sent": 0, "received": 0}
