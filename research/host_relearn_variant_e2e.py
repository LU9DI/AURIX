"""Gate pre-registrado ANTES de implementar (2026-12-14):
variante de conteudo retirado host/ACL/cerebro.

Falha esperada: supressao/purga so de corpo EXATO; braco que
devolve o corpo retirado embutido em texto maior, em caixa alta/
espacos, ou fragmento substancial (>=20 chars normalizados)
reaprende no cache/indice 'aprendido' e serve. Desenho fixado
antes: contencao normalizada (casefold+espacos) nos dois sentidos
-- retirado dentro do texto ou texto-fragmento dentro do retirado
-- suprime resposta (bloqueado_revogado, outbound honesto) e purga
cache/'aprendido'; transicao purga cache variante; flush e braco
local idem. Excecao: texto contido em corpo APLICADA (versao nova
citando a antiga) e legitimo diferente aprendem/servem. Corpo
retirado curto (<20) so exato, p/ nao censurar coincidencia.
Limiares abaixo; fixtures sem credencial/download/API paga/AGPL.
"""
from host_cycle_fixture import (FIX, block_sockets, finish, make_host)
from aurix.acl import make_bundle
from aurix.offline_brain import Arm

block_sockets()
TH = {"revoked": 10, "variant_suppressed": 10,
      "variant_leak_max": 0, "cache_after_variant": 0,
      "learned_after_variant": 0, "arm_activations": 10,
      "legit_learn_ok": 1, "applied_quote_ok": 1,
      "preexisting_cache_purged_min": 1,
      "preexisting_ask_blocked": 1, "preexisting_learned_after": 0,
      "flush_variant_suppressed": 1, "local_arm_suppressed": 1,
      "audit_payload_max": 0, "external_max": 0,
      "fixed_before_running": "2026-12-14"}


def body(i):
    return f"fontetema{i} fontealfa{i} texto completo detalhado"


def doc(i, created=1000, *, text=None, bid=None):
    return make_bundle(
        bundle_id=bid or f"v1-{i}", source="fonte", destination="*",
        payload={"source": "fonte", "id": f"doc-{i}",
                 "title": f"Doc {i}", "body": text or body(i),
                 "links": []},
        now=created, attest=FIX.attest)


def tomb(i, created=1200):
    return make_bundle(
        bundle_id=f"t-{i}", source="fonte", destination="*",
        payload={"source": "fonte", "id": f"doc-{i}", "title": "",
                 "body": "", "links": [], "revoked": True},
        now=created, attest=FIX.attest)


def variant(i):
    if i % 3 == 0:  # embutido em texto maior
        return f"resumo previo {body(i)} nota final"
    if i % 3 == 1:  # caixa alta + espacos
        return body(i).upper().replace(" ", "   ")
    return body(i).rsplit(" ", 1)[0]  # fragmento substancial


def main():
    out = {"gate": "host_relearn_variant"}
    def arm_fn(query):
        for i in range(10):
            if f"fontetema{i}" in query:
                return f"<p>{variant(i)}</p>"
        return "<p>outrotema outroalfa</p>"
    host, arm = make_host(arm_fn=arm_fn)
    for i in range(10):
        host.receive_bundle(doc(i), now=1000)
    out["revoked"] = sum(
        host.receive_bundle(tomb(i), now=1200)["state"] == "revogada"
        for i in range(10))
    host.set_online(True)
    results = [host.ask(f"fontetema{i} fontealfa{i}", now=1300)
               for i in range(10)]
    out["variant_suppressed"] = sum(
        r["status"] == "bloqueado_revogado" and r["outbound"]
        for r in results)
    out["variant_leak_max"] = sum(
        "fontetema" in str(r.get("answer")).lower() for r in results)
    out["cache_after_variant"] = len(host.brain.cache)
    out["learned_after_variant"] = sum(
        1 for (s, _) in host.session.index._entries
        if s == "aprendido")
    out["arm_activations"] = arm.activations
    legit = host.ask("outrotema outroalfa", now=1400)
    out["legit_learn_ok"] = int(legit["status"] == "ok"
                                and len(host.brain.cache) == 1)
    # Flush cuja resposta e variante do revogado.
    host.set_online(False)
    host.ask("fontetema0 fontealfa0", now=1500)
    host.set_online(True)
    flushed = host.flush(now=1600)
    out["flush_variant_suppressed"] = int(
        flushed["brain"] == ["bloqueado_revogado"]
        and len(host.brain.cache) == 1)
    # Braco local idem, sem outbound.
    host2, _ = make_host(name="no-b")
    host2.brain.arms.insert(0, Arm(
        "local", "local", lambda q: f"<p>{variant(0)}</p>"))
    host2.receive_bundle(doc(0), now=1000)
    host2.receive_bundle(tomb(0), now=1200)
    local = host2.ask("fontetema0 fontealfa0", now=1300)
    out["local_arm_suppressed"] = int(
        local["status"] == "bloqueado_revogado"
        and not local["outbound"] and len(host2.brain.cache) == 0)
    # Versao nova aplicada citando a antiga serve normal.
    host3, _ = make_host(name="no-c")
    host3.receive_bundle(doc(0), now=1000)
    host3.receive_bundle(doc(
        0, 1100, bid="v2-0",
        text=f"novotema0 novoalfa0 cita {body(0)} fim"), now=1100)
    quoted = host3.ask("novotema0 novoalfa0", now=1200)
    out["applied_quote_ok"] = int(quoted["status"] == "ok"
                                  and "novotema0" in quoted["answer"])
    # Variante aprendida ANTES da revogacao: transicao purga cache,
    # pergunta purga 'aprendido' e nao serve.
    host4, _ = make_host(name="no-d")
    host4.receive_bundle(doc(0), now=1000)
    host4.brain.cache.learn(title="consulta", body=variant(0),
                            source="braco-online:busca", now=1000)
    host4.session.index.register("aprendido", "doc-x",
                                 title="consulta", body=variant(0),
                                 links=[])
    revoked = host4.receive_bundle(tomb(0), now=1200)
    out["preexisting_cache_purged_min"] = revoked.get(
        "cache_purged", 0)
    asked = host4.ask("fontetema0 fontealfa0", now=1300)
    out["preexisting_ask_blocked"] = int(
        asked["status"] == "bloqueado_revogado")
    out["preexisting_learned_after"] = sum(
        1 for (s, _) in host4.session.index._entries
        if s == "aprendido")
    out["audit_payload_max"] = int("fontetema" in str(host.audit))
    finish(out, TH, "results-host-relearn-variant-2026-12-14.json",
           "variante contida/fragmento/caixa do retirado nao "
           "reaprende nem serve; aplicada citando e legitimo ok; "
           "fixtures")


if __name__ == "__main__":
    main()
