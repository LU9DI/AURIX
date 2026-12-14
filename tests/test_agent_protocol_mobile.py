import pytest

from aurix.agent_protocol import AgentCard, AgentClient, AgentDirectory, LocalAgentNode
from aurix.content_index import ContentIndex
from aurix.mobile import MobileAction, MobileSession, SimulatedDevice
from aurix.peerweb import EmbeddedSurface


def _card(agent_id="agent-1", **kw):
    return AgentCard(agent_id=agent_id, label="claude",
                     capabilities=["consult"],
                     description="Especialista em navegação",
                     endpoint_kind="local", terms_acknowledged=True, **kw)


def test_discovery_surface_and_structured_task():
    directory = AgentDirectory()
    directory.register(_card())
    assert directory.discover(query="navegacao",
                              capability="consult")[0].agent_id == "agent-1"
    index = ContentIndex()
    assert directory.publish_to_index(index) == 1
    surf = EmbeddedSurface.from_index(index, host="aurix")
    surf.open("agents--agent-1")
    assert surf.current.url == "agents--agent-1"
    node = LocalAgentNode(_card(), lambda m: {"answer": "ok"})
    client = AgentClient("aurix", directory,
                         authorized_scopes={"consult", "discover"},
                         transports={"agent-1": node.handle})
    reply = client.task("agent-1", "oi", message_id="m1")
    assert reply.correlation_id == "m1" and reply.payload["answer"] == "ok"
    # Exact replay: cached reply, handler not re-run (counting node
    # is covered in the idempotency gate); different content refused.
    again = client.task("agent-1", "oi", message_id="m1")
    assert again.payload == reply.payload
    with pytest.raises(ValueError):
        client.task("agent-1", "outro", message_id="m1")


def test_scope_terms_privacy_refused_before_transport():
    directory = AgentDirectory()
    directory.register(_card())
    directory.register(AgentCard(
        agent_id="remote-1", label="gpt", capabilities=["consult"],
        endpoint_kind="https_api", terms_acknowledged=False))
    calls = []
    transports = {"agent-1": lambda m: calls.append(m),
                  "remote-1": lambda m: calls.append(m)}
    no_scope = AgentClient("aurix", directory, authorized_scopes=set(),
                           transports=transports)
    client = AgentClient("aurix", directory,
                         authorized_scopes={"consult"},
                         transports=transports)
    for fn in (lambda: no_scope.task("agent-1", "x"),
               lambda: client.task("remote-1", "x"),
               lambda: client.task("agent-1", {"nested": {"token": "x"}}),
               lambda: client.task("agent-1", "sk-1234567890abcdefghij")):
        with pytest.raises((ValueError, PermissionError)):
            fn()
    assert calls == []
    exported = directory.export_json()
    fresh = AgentDirectory()
    assert fresh.import_json(exported) == 2
    assert fresh.import_json(exported) == 0  # idempotent


def test_android_operates_ios_limited_forbidden_never():
    apps = ["notas", "mapas"]
    device = SimulatedDevice("android", apps)
    session = MobileSession(device,
                            permissions={"accessibility", "overlay"},
                            authorized_apps=set(apps),
                            authorized_scopes={"operate"})
    assert session.execute(MobileAction("open_app", app="notas"))["status"] \
        == "ok"
    assert session.execute(MobileAction("show_overlay", app="notas"))[
        "status"] == "ok"
    for action in (MobileAction("type_text", app="notas",
                                target="senha", text="x"),
                   MobileAction("tap", app="notas", target="pagar"),
                   MobileAction("tap", app="notas", target="captcha")):
        with pytest.raises(PermissionError):
            session.execute(action, user_confirmed=True)
    assert device.executed == 2
    ios = MobileSession(SimulatedDevice("ios", apps),
                        permissions={"shortcuts", "share"},
                        authorized_apps=set(apps),
                        authorized_scopes={"operate"})
    assert ios.execute(MobileAction("run_shortcut", app="notas",
                                    target="atalho-1"))["status"] == "ok"
    with pytest.raises(PermissionError):
        ios.execute(MobileAction("tap", app="notas", target="item-1"))
    no_perm = MobileSession(SimulatedDevice("android", apps),
                            permissions=set(), authorized_apps=set(apps),
                            authorized_scopes={"operate"})
    with pytest.raises(PermissionError):
        no_perm.execute(MobileAction("open_app", app="notas"))
