"""Gate pre-registrado ANTES de implementar (2026-12-14): relogio
monotonico do host (rollback nao ressuscita expirado/podado).

Falha confirmada: bundle custodia ttl100 recebido em t=1000, podado
por maintenance(t=2000), replay com now=1000 volta a 'confiavel' e
reocupa capacidade; ask(now=True) tambem e aceito. Sem piso de
tempo, expiracao/poda, TTL de cache e validade de concessao valem
so ate o relogio andar para tras.
Limiares: A recebe 5 aplicada+5 custodia+5 verificada (ttl100,
t=1000); maintenance(t=2000) poda 10, mantem aplicada 5; rollback
t=1999 recusado (ValueError) nas 9 entradas com now (receive,
frames, contact, mesh, promote, maintenance, ask, consult, flush)
com mutacao 0 (snapshot identico); now igual ao piso permitido;
5 novos aplicam em t=2000 e cerebro offline responde 10/10;
contato A-B em t=2000 entrega/aplica 5, rollback do par recusado
sem mover nada; mesh com um host em t=3000 recusado em t=2000 sem
mover nada nos 3, mesh em t=3000 faz 3 contatos; now invalido
(bool/-1/str/float) recusado em ask+receive (8) sem mutacao;
restore com now<piso recusado, restore no piso ok e rollback pos-
restart recusado, cerebro 15/15 em t=3001, braco 0; snapshot
antigo sem piso restaura e adota o now do restore como piso;
auditoria sem payload; externas 0. Piso e do host (entradas com
now); uso direto dos componentes e bypass do operador, fora do
gate. Fixtures sem credencial/download/API paga/AGPL.
"""
import copy
import json

from host_cycle_fixture import (block_sockets, bundle, finish,
                                make_host, restore_host)
from aurix.acl import encode_frame  # noqa: E402

block_sockets()
TH = {"purged": 10, "kept_aplicada": 5, "rollback_refused": 9,
      "rollback_mutation_max": 0, "equal_now_ok": 1,
      "new_applied": 5, "brain_offline": 10,
      "contact_applied": 5, "peer_rollback_mutation_max": 0,
      "mesh_rollback_mutation_max": 0, "mesh_contacts": 3,
      "invalid_now_refused": 8, "invalid_mutation_max": 0,
      "restore_rollback_refused": 1, "post_restart_rollback_refused": 1,
      "brain_after_restore": 15, "arm_restored_max": 0,
      "legacy_snapshot_floor": 1, "audit_payload_max": 0,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def refused(fn):
    try:
        fn()
    except ValueError:
        return 1
    return 0


def main():
    out = {"gate": "host_clock_rollback"}
    host, _ = make_host()
    peer, _ = make_host(name="no-b")
    third, _ = make_host(name="no-c")
    for i in range(5):
        assert host.receive_bundle(
            bundle(i, "no-a", prefix="apl", ttl=100),
            now=1000)["state"] == "aplicada"
        assert host.receive_bundle(
            bundle(i, "outro", prefix="cus", ttl=100),
            now=1000)["state"] == "confiavel"
        assert host.receive_bundle(
            bundle(i, "no-a", prefix="ver", ttl=100, forged=True),
            now=1000)["state"] == "verificada"
        assert peer.receive_bundle(
            bundle(i, "no-a", prefix="par", ttl=100000),
            now=1500)["state"] == "confiavel"
    swept = host.maintenance(now=2000)
    out["purged"] = swept["acl_purged"]
    out["kept_aplicada"] = swept["acl_kept_aplicada"]
    before = copy.deepcopy(host.snapshot_state())
    frame = encode_frame(bundle(0, "outro", prefix="cus", ttl=100))
    attempts = [
        lambda: host.receive_bundle(
            bundle(0, "outro", prefix="cus", ttl=100), now=1999),
        lambda: host.receive_frames([frame], now=1999),
        lambda: host.contact(peer, now=1999),
        lambda: type(host).mesh_round([host, peer], now=1999),
        lambda: host.promote_pending(now=1999),
        lambda: host.maintenance(now=1999),
        lambda: host.ask("apltema0 aplalfa0", now=1999),
        lambda: host.consult("agente-0", {"q": "x"},
                             grant_id="root", now=1999),
        lambda: host.flush(now=1999),
    ]
    out["rollback_refused"] = sum(refused(fn) for fn in attempts)
    out["rollback_mutation_max"] = int(
        before != host.snapshot_state()
        or peer.acl.counts()["confiavel"] != 5)
    out["equal_now_ok"] = int(
        host.maintenance(now=2000)["acl_purged"] == 0)
    out["new_applied"] = sum(
        host.receive_bundle(bundle(i, "no-a", prefix="novo", now=2000),
                            now=2000)["state"] == "aplicada"
        for i in range(5))
    out["brain_offline"] = sum(
        host.ask(f"{p}tema{i} {p}alfa{i}", now=2000)["status"] == "ok"
        for p in ("apl", "novo") for i in range(5))
    host.contact(peer, now=2000)
    out["contact_applied"] = sum(
        host.acl.state_of(f"par-{i}") == "aplicada" for i in range(5))
    snap_a, snap_b = host.snapshot_state(), peer.snapshot_state()
    assert refused(lambda: peer.contact(host, now=1999)) == 1
    out["peer_rollback_mutation_max"] = int(
        snap_a != host.snapshot_state()
        or snap_b != peer.snapshot_state())
    third.maintenance(now=3000)
    snaps = [h.snapshot_state() for h in (host, peer, third)]
    assert refused(lambda: type(host).mesh_round(
        [host, peer, third], now=2000)) == 1
    out["mesh_rollback_mutation_max"] = int(
        snaps != [h.snapshot_state() for h in (host, peer, third)])
    out["mesh_contacts"] = type(host).mesh_round(
        [host, peer, third], now=3000)["contacts"]
    before = copy.deepcopy(host.snapshot_state())
    out["invalid_now_refused"] = sum(
        refused(lambda bad=bad: host.ask("apltema0 aplalfa0", now=bad))
        + refused(lambda bad=bad: host.receive_bundle(
            bundle(9, "no-a", prefix="inv", now=3000), now=bad))
        for bad in (True, -1, "agora", 1.5))
    out["invalid_mutation_max"] = int(before != host.snapshot_state())
    state = copy.deepcopy(host.snapshot_state())
    out["restore_rollback_refused"] = refused(
        lambda: restore_host(copy.deepcopy(state), now=2999))
    restored, arm2 = restore_host(copy.deepcopy(state), now=3000)
    out["post_restart_rollback_refused"] = refused(
        lambda: restored.ask("apltema0 aplalfa0", now=2999))
    out["brain_after_restore"] = sum(
        restored.ask(f"{p}tema{i} {p}alfa{i}",
                     now=3001)["status"] == "ok"
        for p in ("apl", "novo", "par") for i in range(5))
    out["arm_restored_max"] = arm2.activations
    legacy = copy.deepcopy(state)
    legacy.pop("last_now", None)
    import hashlib
    legacy["checksum"] = hashlib.sha256(json.dumps(
        {k: v for k, v in legacy.items() if k != "checksum"},
        sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()
    legacy_host, _ = restore_host(legacy, now=3000)
    out["legacy_snapshot_floor"] = refused(
        lambda: legacy_host.ask("apltema0 aplalfa0", now=2999))
    out["audit_payload_max"] = int("tema" in json.dumps(host.audit))
    finish(out, TH, "results-host-clock-rollback-2026-12-14.json",
           "fixtures; piso monotonico do host, rollback recusado "
           "sem mutacao, piso persiste no snapshot; sem servico/"
           "credencial/download/API paga/AGPL")


if __name__ == "__main__":
    main()
