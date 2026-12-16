"""Suite-wide fixtures.

Modules in OFFLINE_MODULES exercise the offline brain/host/session and
must run with AURIX_OFFLINE=1. They used to set it at import time via
os.environ.setdefault, which leaked into every other test module during
collection and broke the online-mock suites (research, providers,
orchestrator) whenever the full suite ran. Scope it per test instead:
offline modules get the flag, all other tests run with it unset (an
operator-exported AURIX_OFFLINE is left untouched for offline modules
and cleared elsewhere so collection order cannot change results).
"""

import pytest

OFFLINE_MODULES = {
    "test_host",
    "test_host_cache_purge",
    "test_host_capacity_pressure",
    "test_host_clock",
    "test_host_cycles",
    "test_host_expiry",
    "test_host_revoke",
    "test_host_supersede",
    "test_host_unpin",
    "test_session",
    "test_structured_repair",
}


@pytest.fixture(autouse=True)
def _scope_offline_flag(request, monkeypatch):
    if request.module.__name__.rsplit(".", 1)[-1] in OFFLINE_MODULES:
        monkeypatch.setenv("AURIX_OFFLINE", "1")
    else:
        monkeypatch.delenv("AURIX_OFFLINE", raising=False)


def pytest_runtest_logreport(report):
    # TEMP diagnostic (reverted before merge): surface failing
    # nodeids as GitHub annotations, CI log is not readable here.
    if report.failed:
        print(f"::error title=FAILED::{report.nodeid}")
