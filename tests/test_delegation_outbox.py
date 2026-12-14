"""Delegation attenuation, offline outbox, mobile plan preflight."""
import pytest

from aurix.agent_protocol import AgentMessage
from aurix.content_index import ContentIndex
from aurix.delegation import DelegationLedger, OfflineOutbox, publish_status
from aurix.mobile import MobileAction, MobileSession, SimulatedDevice


def ledger():
    led = DelegationLedger(user_scopes={"consult", "operate"}, max_depth=2)
    led.issue_root("r", holder="aurix", scopes={"consult"},
                   budget=20, expires_at=50)
    return led


def test_attenuation_and_cascade():
    led = ledger()
    led.delegate("a", parent_id="r", holder="a-h", scopes={"consult"},
                 budget=10, expires_at=40)
    with pytest.raises(PermissionError):
        led.delegate("b", parent_id="a", holder="aurix",
                     scopes={"consult"}, budget=1, expires_at=40)
    with pytest.raises(PermissionError):
        led.delegate("b", parent_id="a", holder="b-h",
                     scopes={"consult", "operate"}, budget=1,
                     expires_at=40)
    led.revoke("r")
    with pytest.raises(PermissionError):
        led.spend("a", scope="consult", amount=1, now=1)


def test_outbox_revalidates_at_send():
    led = ledger()
    led.delegate("g", parent_id="r", holder="g-h", scopes={"consult"},
                 budget=5, expires_at=50)
    box = OfflineOutbox()
    msg = AgentMessage(message_id="m1", sender="aurix",
                       recipient="peer", kind="task", scope="consult",
                       payload={"task": "resumo"})
    box.enqueue(msg, grant_id="g", now=1)
    sent = []
    out = box.flush(lambda m: sent.append(m), ledger=led, now=2,
                    online=False)
    assert out == {"sent": 0, "dropped": 0, "retained": 1} and not sent
    led.revoke("g")
    out = box.flush(lambda m: sent.append(m), ledger=led, now=2,
                    online=True)
    assert out == {"sent": 0, "dropped": 1, "retained": 0} and not sent


def test_mobile_plan_preflight_and_status_card():
    dev = SimulatedDevice("android", ["app-1"])
    ses = MobileSession(dev, permissions={"accessibility"},
                        authorized_apps={"app-1"},
                        authorized_scopes={"operate"})
    with pytest.raises(PermissionError):
        ses.execute_plan([MobileAction("tap", "app-1"),
                          MobileAction("type_text", "app-1",
                                       target="senha")])
    assert dev.executed == 0
    assert ses.execute_plan([MobileAction("tap", "app-1")])["completed"] == 1
    index = ContentIndex()
    assert publish_status(index, ledger=ledger(),
                          outbox=OfflineOutbox()) == 1
    assert index.search("delegacao fila offline")[0]["id"] == "delegacao-fila"
