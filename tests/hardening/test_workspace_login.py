import pytest

from citymind.dashboard.auth import local_login_allowed


@pytest.mark.parametrize("address,correct,allowed", [
    ("127.0.0.1", True, True), ("::1", True, True), ("localhost", False, False),
    ("0.0.0.0", True, False), ("", True, False),
])
def test_local_login(monkeypatch, address, correct, allowed):
    monkeypatch.delenv("CITYMIND_CONTAINER_BIND", raising=False)
    monkeypatch.setenv("CITYMIND_WORKSPACE_PASSWORD", "a" * 64)
    assert local_login_allowed(address, "a" * 64 if correct else "wrong") is allowed
    monkeypatch.setenv("CITYMIND_API_VIEWER_KEY", "a" * 64)
    assert not local_login_allowed(address, "a" * 64)
