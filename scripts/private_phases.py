"""Reject any missing, repeated, skipped or unexpected hardening phase."""
from collections import Counter

import pytest

from ci_offline_regression import Execution


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtestloop(session):
    nodes = [item.nodeid for item in session.items]
    execution = Execution()
    plugins = session.config.pluginmanager
    plugins.register(execution)
    try:
        result = yield
    finally:
        plugins.unregister(execution)
    expected = Counter((node, phase) for node in nodes for phase in ("setup", "call", "teardown"))
    if session.testsfailed or len(nodes) != len(set(nodes)) or execution.passed != expected:
        raise pytest.UsageError("Incomplete private hardening execution")
    return result
