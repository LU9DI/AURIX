"""Gate pre-registrado ANTES de implementar (2026-12-14): limites
vivos de armazenamento restantes alinhados aos tetos de restore.

Ledger cap10: 10 grants, proximos 5 recusados sem gravar, grant
existente segue revogavel/check. Outbound cerebro cap10: 15 asks
online ok, registro <=10 com descartes >=5 contados (anel, nao
bloqueia resposta). Auditoria mobile cap10: 15 acoes executadas,
log <=10 descartes >=5. Capacidades invalidas (0/bool) recusadas
nos 3. Externas 0. Fixtures, sem credencial/download/API paga/AGPL.
"""
from host_cycle_fixture import block_sockets, finish

block_sockets()
TH = {"ledger_at_cap": 10, "ledger_over_cap_refused": 5,
      "ledger_existing_ok": 1, "outbound_ok": 15,
      "outbound_max": 10, "outbound_dropped_min": 5,
      "mobile_executed": 15, "mobile_audit_max": 10,
      "mobile_audit_dropped_min": 5, "invalid_capacity_refused": 6,
      "external_max": 0, "fixed_before_running": "2026-12-14"}


def main():
    from aurix.content_index import ContentIndex
    from aurix.delegation import DelegationLedger
    from aurix.mobile import MobileAction, MobileSession, SimulatedDevice
    from aurix.offline_brain import Arm, OfflineBrain

    out = {"gate": "storage_limits_live"}
    ledger = DelegationLedger(user_scopes={"consult"}, capacity=10)
    for i in range(10):
        ledger.issue_root(f"g{i}", holder="aurix", scopes={"consult"},
                          budget=10, expires_at=100000)
    refused = 0
    for i in range(10, 15):
        try:
            ledger.issue_root(f"g{i}", holder="aurix",
                              scopes={"consult"}, budget=10,
                              expires_at=100000)
        except ValueError:
            refused += ledger.get(f"g{i}") is None
    out["ledger_at_cap"] = len(ledger._grants)
    out["ledger_over_cap_refused"] = refused
    ledger.revoke("g0")
    try:
        ledger.check("g0", scope="consult", amount=1, now=1)
        out["ledger_existing_ok"] = 0
    except PermissionError:
        ledger.check("g1", scope="consult", amount=1, now=1)
        out["ledger_existing_ok"] = 1

    arm = Arm("busca", "online", lambda q: f"<p>{q} resposta</p>")
    brain = OfflineBrain(index=ContentIndex(), arms=[arm], online=True,
                         outbound_capacity=10)
    out["outbound_ok"] = sum(
        brain.ask(f"tema{i} rio{i}", now=1000)["status"] == "ok"
        for i in range(15))
    out["outbound_max"] = len(brain.outbound)
    out["outbound_dropped_min"] = brain.outbound_dropped

    device = SimulatedDevice("android", ["app-a"])
    mobile = MobileSession(device, permissions={"accessibility"},
                           authorized_apps={"app-a"},
                           authorized_scopes={"operate"},
                           audit_capacity=10)
    for _ in range(15):
        mobile.execute(MobileAction(kind="open_app", app="app-a"))
    out["mobile_executed"] = device.executed
    out["mobile_audit_max"] = len(mobile.audit_log)
    out["mobile_audit_dropped_min"] = mobile.audit_dropped

    invalid = 0
    for make in (
            lambda: DelegationLedger(user_scopes={"consult"},
                                     capacity=0),
            lambda: DelegationLedger(user_scopes={"consult"},
                                     capacity=True),
            lambda: OfflineBrain(index=ContentIndex(),
                                 outbound_capacity=0),
            lambda: OfflineBrain(index=ContentIndex(),
                                 outbound_capacity=True),
            lambda: MobileSession(device, permissions=set(),
                                  authorized_apps=set(),
                                  authorized_scopes=set(),
                                  audit_capacity=0),
            lambda: MobileSession(device, permissions=set(),
                                  authorized_apps=set(),
                                  authorized_scopes=set(),
                                  audit_capacity=True)):
        try:
            make()
        except ValueError:
            invalid += 1
    out["invalid_capacity_refused"] = invalid
    finish(out, TH, "results-storage-limits-2026-12-14.json",
           "fixtures; teto vivo = teto restore, recusa/anel contado "
           "sem eviccao silenciosa; sem servico/credencial/download/"
           "API paga/AGPL")


if __name__ == "__main__":
    main()
