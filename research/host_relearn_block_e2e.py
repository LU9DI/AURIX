"""Gate pre-registrado ANTES de implementar (2026-12-14):
reaprendizado de conteudo retirado host/ACL/cerebro.

Falha esperada: apos purga, braco online/local devolve o corpo
exato revogado/substituido/despinado, cerebro aprende no cache/
indice 'aprendido' e volta a servir. Desenho fixado antes: host
suprime resposta cujo corpo exato esta retirado (revogada,
substituida, despinada; forjado/aplicada nao), purga cache e
entrada 'aprendido' exatos, status bloqueado_revogado com
outbound honesto; flush idem. Corpo diferente aprende normal.
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
import copy

from host_cycle_fixture import (FIX, block_sockets, finish, make_host,
                                restore_host)
from aurix.acl import make_bundle

block_sockets()
TH = {"revoked": 10, "relearn_suppressed": 10,
      "relearn_answer_leak_max": 0, "cache_after_relearn": 0,
      "learned_index_after_relearn": 0, "arm_activations": 10,
      "legit_learn_ok": 1, "supersede_relearn_suppressed": 1,
      "brain_new_kept": 1, "unpin_relearn_suppressed": 1,
      "flush_suppressed": 1, "restore_brain_max": 0,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def doc(i, created=1000, *, prefix="fonte", bid=None):
    return make_bundle(
        bundle_id=bid or f"v1-{i}", source="fonte", destination="*",
        payload={"source": "fonte", "id": f"doc-{i}",
                 "title": f"Doc {i}",
                 "body": f"{prefix}tema{i} {prefix}alfa{i} texto",
                 "links": []},
        now=created, attest=FIX.attest)


def tomb(i, created=1200):
    return make_bundle(
        bundle_id=f"t-{i}", source="fonte", destination="*",
        payload={"source": "fonte", "id": f"doc-{i}", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=created, attest=FIX.attest)


def arm_returning(mapping):
    def run(query):
        for token, body in mapping.items():
            if token in query:
                return f"<p>{body}</p>"
        return "<p>outrotema outroalfa</p>"
    return run


def main():
    out = {"gate": "host_relearn_block"}
    bodies = {f"fontetema{i}": f"fontetema{i} fontealfa{i} texto"
              for i in range(10)}
    host, arm = make_host(arm_fn=arm_returning(bodies))
    for i in range(10):
        host.receive_bundle(doc(i), now=1000)
    out["revoked"] = sum(
        host.receive_bundle(tomb(i), now=1200)["state"] == "revogada"
        for i in range(10))
    host.set_online(True)
    results = [host.ask(f"fontetema{i} fontealfa{i}", now=1300)
               for i in range(10)]
    out["relearn_suppressed"] = sum(
        r["status"] == "bloqueado_revogado" and r["outbound"]
        for r in results)
    out["relearn_answer_leak_max"] = sum(
        "fontetema" in str(r.get("answer")) for r in results)
    out["cache_after_relearn"] = len(host.brain.cache)
    out["learned_index_after_relearn"] = sum(
        1 for (source, _) in host.session.index._entries
        if source == "aprendido")
    out["arm_activations"] = arm.activations
    legit = host.ask("outrotema outroalfa", now=1400)
    out["legit_learn_ok"] = int(legit["status"] == "ok"
                                and len(host.brain.cache) == 1)
    # Flush de pendente cuja resposta e o corpo revogado.
    host.set_online(False)
    host.ask("fontetema0 fontealfa0", now=1500)
    host.set_online(True)
    flushed = host.flush(now=1600)
    out["flush_suppressed"] = int(
        flushed["brain"] == ["bloqueado_revogado"]
        and len(host.brain.cache) == 1)
    restored, _ = restore_host(
        copy.deepcopy(host.snapshot_state()), now=1700)
    out["restore_brain_max"] = sum(
        restored.ask(f"fontetema{i} fontealfa{i}",
                     now=1700)["status"] == "ok" for i in range(10))
    # Substituido e despinado tambem nao reaprendem.
    host2, _ = make_host(name="no-b", arm_fn=arm_returning(bodies))
    host2.receive_bundle(doc(0), now=1000)
    host2.receive_bundle(doc(0, 1100, prefix="novo", bid="v2-0"),
                         now=1100)
    host2.set_online(True)
    out["supersede_relearn_suppressed"] = int(
        host2.ask("fontetema0 fontealfa0",
                  now=1200)["status"] == "bloqueado_revogado")
    out["brain_new_kept"] = int(
        host2.ask("novotema0 novoalfa0", now=1200)["status"] == "ok")
    host3, _ = make_host(name="no-c", arm_fn=arm_returning(bodies))
    host3.receive_bundle(doc(0), now=1000)
    host3.acl.boundary.verifier = None
    host3.revalidate_trust(now=1100)
    host3.set_online(True)
    out["unpin_relearn_suppressed"] = int(
        host3.ask("fontetema0 fontealfa0",
                  now=1200)["status"] == "bloqueado_revogado")
    out["audit_payload_max"] = int("fontetema" in str(host.audit))
    finish(out, TH, "results-host-relearn-block-2026-12-14.json",
           "corpo retirado nao reaprende via braco/flush; legitimo "
           "aprende; fixtures")


if __name__ == "__main__":
    main()
