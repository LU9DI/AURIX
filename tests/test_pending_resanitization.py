"""pending_queue/drop_pending re-sanitizam na leitura.

A fila nasce sanitizada, mas termo que vira privado depois (ou
entrada plantada fora do ask) saia cru ao host na listagem e no
eco do drop. Mesma regra do state: redige na exibicao, credencial
suprime como [redigido] sem eco, slot/indice ficam p/ cancelar;
a fila interna nao muda (flush ja re-sanitiza antes do egress).
"""
import json

from aurix.content_index import ContentIndex
from aurix.host_contract import HostContract, contract_schema
from aurix.offline_brain import OfflineBrain, PrivacySanitizer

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


def test_newly_private_term_redacted_in_queue_and_drop():
    host, brain = _host()
    _op(host, op="ask", now=NOW,
        query="fotossintese ProjetoX plantas")
    # Operador marca o termo como privado DEPOIS do enfileiramento.
    brain.sanitizer.private_terms.append("ProjetoX")
    queue = _op(host, op="pending_queue")
    assert "ProjetoX" not in json.dumps(queue)
    assert queue["pending"] == ["fotossintese [redigido] plantas"]
    # Exibicao nao muta a fila: indice segue enderecavel.
    assert brain.pending == ["fotossintese ProjetoX plantas"]
    dropped = _op(host, op="drop_pending", index=0)
    assert "ProjetoX" not in json.dumps(dropped)
    assert dropped["dropped"] == "fotossintese [redigido] plantas"
    assert dropped["pending"] == 0
    assert brain.pending == []


def test_credential_pending_suppressed_keeps_slot():
    host, brain = _host()
    # Entrada plantada fora do ask (snapshot de terceiro/host).
    brain.pending.append("magma senha=segredo123")
    brain.pending.append("basalto rocha")
    queue = _op(host, op="pending_queue")
    assert "segredo123" not in json.dumps(queue)
    assert queue["pending"] == ["[redigido]", "basalto rocha"]
    dropped = _op(host, op="drop_pending", index=1)
    assert dropped["dropped"] == "basalto rocha"
    assert _op(host, op="pending_queue")["pending"] == ["[redigido]"]


def test_pii_pending_redacted_and_schema_advertises():
    host, brain = _host()
    brain.pending.append("contato ana@exemplo.com magma")
    queue = _op(host, op="pending_queue")
    assert "ana@exemplo.com" not in json.dumps(queue)
    assert queue["pending"] == ["contato [redigido] magma"]
    guarantees = " ".join(contract_schema()["guarantees"])
    assert "pending_queue" in guarantees
    assert "re-sanitized at read time" in guarantees
    # Sanitizer trocado pelo operador tambem vale na leitura.
    brain.sanitizer = PrivacySanitizer(private_terms=["magma"])
    assert _op(host, op="pending_queue")["pending"] == \
        ["contato [redigido] [redigido]"]
