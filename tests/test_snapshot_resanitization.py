"""brain_snapshot/restart_snapshot re-sanitizam na EXPORTACAO.

Snapshot persiste fora do processo (host guarda p/ restart), mas
exportava cache+pending crus: termo que virou privado depois do
learn/enfileiramento, PII/instrucao/credencial plantada fora do
learn e alias de feedback com termo hoje privado vazavam p/ o
armazenamento do host -- o que ask/open_cache/pending_queue ja
nao mostram. Mesma regra: redige, instrucao sai, credencial
exclui doc/pending sem eco, id exportado recalculado p/ o
restore conferir, colisao pos-redacao funde.
"""
import json
from collections import Counter

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import OfflineBrain, SemanticCache

NOW = 1_700_000_000


def _host():
    idx = ContentIndex()
    idx.register("web", "a1", title="Peer", body="peer offline")
    brain = OfflineBrain(index=idx, online=False)
    return HostContract.from_index(idx, host="aegis", brain=brain), brain


def _op(host, **req):
    reply = host.handle({"version": 1, **req})
    assert reply["ok"], reply
    json.dumps(reply)
    return reply["result"]


def test_newly_private_term_redacted_in_snapshot_and_restores():
    host, brain = _host()
    doc_id = brain.cache.learn(
        title="ProjetoX magma", body="magma do ProjetoX basalto",
        source="host:web", now=NOW)
    brain.cache._docs[doc_id]["alias"] = Counter(
        {"projetox": 2, "magma": 1})
    brain.pending.append("fotossintese ProjetoX plantas")
    brain.sanitizer.private_terms.append("ProjetoX")
    snap = _op(host, op="brain_snapshot")["snapshot"]
    blob = json.dumps(snap).lower()
    assert "projetox" not in blob
    (doc,) = snap["cache"]["docs"]
    assert doc["title"] == "[redigido] magma"
    assert doc["alias"] == {"magma": 1}
    assert snap["pending"] == ["fotossintese [redigido] plantas"]
    # Exportacao nao muta o vivo; restore do exportado confere
    # (id recalculado) e volta offline com a forma redigida.
    assert "ProjetoX" in brain.cache._docs[doc_id]["title"]
    restored = OfflineBrain.restore_state(
        snap, sanitizer=brain.sanitizer)
    assert restored.online is False
    assert restored.pending == snap["pending"]
    assert restored.cache.open_doc(
        doc["id"], now=NOW,
        sanitizer=brain.sanitizer)["title"] == "[redigido] magma"


def test_credential_doc_and_pending_excluded_without_echo():
    host, brain = _host()
    brain.cache.learn(title="Magma", body="magma basalto rocha",
                      source="host:web", now=NOW)
    # Plantados fora do learn (snapshot de terceiro/host).
    brain.cache._docs["plantado"] = {
        "id": "plantado", "title": "segredo",
        "body": "senha=segredo123 magma", "source": "host:web",
        "learned_at": NOW, "tokens": Counter(),
        "alias": Counter(), "demoted": 0}
    brain.pending += ["magma senha=segredo123",
                      "contato ana@exemplo.com magma"]
    for op in ("brain_snapshot", "restart_snapshot"):
        snap = _op(host, op=op)["snapshot"]
        blob = json.dumps(snap)
        assert "segredo123" not in blob
        assert "ana@exemplo.com" not in blob
        brain_snap = snap if op == "brain_snapshot" else snap["brain"]
        assert [d["title"] for d in brain_snap["cache"]["docs"]] \
            == ["Magma"]
        assert brain_snap["pending"] == ["contato [redigido] magma"]
    guarantees = " ".join(contract_schema()["guarantees"])
    assert "re-sanitized at export time" in guarantees


def test_redaction_collision_merges_and_default_export_cleans():
    cache = SemanticCache()
    cache.learn(title="ProjetoX magma", body="magma basalto",
                source="host:web", now=NOW)
    other = cache.learn(title="ProjetoY magma", body="magma basalto",
                        source="host:web", now=NOW + 10)
    cache._docs[other]["alias"] = Counter({"magma": 3})
    from aurix.offline_brain import PrivacySanitizer
    state = cache.export_state(sanitizer=PrivacySanitizer(
        private_terms=["ProjetoX", "ProjetoY"]))
    (doc,) = state["docs"]
    assert doc["learned_at"] == NOW + 10
    assert doc["alias"] == {"magma": 3}
    assert len(SemanticCache.import_state(state)) == 1
    # Sem sanitizer do operador, o padrao ainda limpa plantado.
    cache._docs["plantado"] = {
        "id": "plantado", "title": "ana@exemplo.com",
        "body": "magma", "source": "host:web", "learned_at": NOW,
        "tokens": Counter(), "alias": Counter(), "demoted": 0}
    assert "ana@exemplo.com" not in json.dumps(cache.export_state())
