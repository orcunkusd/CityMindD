def test_session_invalidation(monkeypatch):
    from citymind.dashboard.auth import session_proof, valid_session
    host = "127.0.0.1"
    monkeypatch.setenv("CITYMIND_WORKSPACE_PASSWORD", "a" * 64)
    proof = session_proof(host, "a" * 64, 0)
    assert valid_session(proof, host, 899)
    assert not valid_session(proof, host, 900)
    assert not valid_session((0, 3599, proof[2]), host, 3600)
    assert not valid_session(proof, "::1", 1)
    monkeypatch.setenv("CITYMIND_WORKSPACE_PASSWORD", "b" * 64)
    assert not valid_session(proof, host, 1)
