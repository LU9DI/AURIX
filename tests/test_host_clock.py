"""Relogio monotonico do host: rollback nao ressuscita expirado."""
import copy
import os

os.environ.setdefault("AURIX_OFFLINE", "1")

import pytest

from test_host import bundle, make, rechecksum


def test_rollback_refused_without_mutation_and_equal_now_ok():
    host, _, _ = make()
    assert host.receive_bundle(bundle(), now=1000)["state"] == "aplicada"
    host.maintenance(now=2000)
    before = copy.deepcopy(host.snapshot_state())
    for fn in (lambda: host.receive_bundle(bundle(1), now=1999),
               lambda: host.ask("tema0 alfa0", now=1999),
               lambda: host.maintenance(now=1999),
               lambda: host.flush(now=1999),
               lambda: host.promote_pending(now=1999)):
        with pytest.raises(ValueError):
            fn()
    assert host.snapshot_state() == before
    assert host.last_now == 2000
    assert host.ask("tema0 alfa0", now=2000)["status"] == "ok"


def test_invalid_now_refused():
    host, _, _ = make()
    for bad in (True, -1, "agora", 1.5, 2**40 + 1):
        with pytest.raises(ValueError):
            host.ask("tema0 alfa0", now=bad)
    assert host.last_now is None


def test_floor_persists_and_legacy_snapshot_adopts_restore_now():
    host, _, _ = make()
    host.receive_bundle(bundle(), now=1000)
    host.maintenance(now=2000)
    state = host.snapshot_state()
    assert state["last_now"] == 2000
    with pytest.raises(ValueError):
        type(host).restore_state(
            copy.deepcopy(state), boundary=host.acl.boundary, now=1999,
            transports={})
    legacy = copy.deepcopy(state)
    legacy.pop("last_now")
    restored = type(host).restore_state(
        rechecksum(legacy), boundary=host.acl.boundary, now=2000,
        transports={})
    assert restored.last_now == 2000
    with pytest.raises(ValueError):
        restored.ask("tema0 alfa0", now=1999)
