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


def test_snapshot_contract(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta
    import json
    import pytest
    from citymind.ingestion import snapshot as s
    from citymind.network.client import _authorize_request
    from citymind.network.errors import URLPolicyViolation

    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    monkeypatch.delenv("CITYMIND_OPENAQ_PROFILE", raising=False)
    with pytest.raises(PermissionError):
        s.run()
    now = datetime(2026, 1, 4, tzinfo=UTC)
    parameter = dict(name="pm25", units="µg/m³")
    station = dict(id=2946, country=dict(code="TR"), timezone="Europe/Istanbul", isMobile=False,
                   coordinates=dict(latitude=38.4, longitude=27.1), provider=dict(id=7),
                   sensors=[dict(id=2078778, parameter=parameter)],
                   licenses=[dict(id=8, dateFrom="2020-01-01", dateTo=None)])
    changes = {}
    def get(path, window):
        policy, _ = _authorize_request("openaq", "https://api.openaq.org" + path, window, {"X-API-Key": "test"})
        if path == s.LOCATION:
            return json.dumps(dict(results=[station])).encode()
        assert "datetime_from=" in policy.target
        batch = []
        for i in range(51):
            t = now - timedelta(hours=i)
            if window.start <= t:
                batch.append(dict(parameter=parameter, value=changes.get(i, 2.), coverage=dict(percentComplete=100),
                                  period=dict(datetimeTo=dict(utc=t.isoformat()), interval="01:00:00",
                                              datetimeFrom=dict(utc=(t-timedelta(hours=1)).isoformat()))))
        return json.dumps(dict(meta=dict(found=len(batch), limit=50, page=window.page),
                               results=batch[(window.page-1)*50:window.page*50])).encode()
    approval = s.Approval(7, 8, 72)
    with pytest.raises(URLPolicyViolation):
        get(s.READINGS, s.Window(now-timedelta(days=8), now))
    with pytest.raises(ValueError):
        s.collect(s.Approval(7, 9), get, now)
    assert s.collect(approval, get, now) == dict(inserted=51, accepted=51, pages=2)
    assert s.collect(approval, get, now) == dict(inserted=0, accepted=3, pages=1)
    changes[1] = 4.
    with pytest.raises(ValueError, match="Conflicting"):
        s.collect(approval, get, now)
    assert len(s.archive.history(100)) == 51 and s.status()["accepted"] == 3
    parameter["units"] = "ppm"
    with pytest.raises(ValueError, match="parameter"):
        s.collect(approval, get, now)
    station["sensors"] = []
    with pytest.raises(ValueError):
        s.collect(approval, get, now)


def test_synthetic_policy_and_redaction(monkeypatch):
    import pytest
    from citymind.evaluation.policy_cases import evaluate
    from citymind.agents import rails
    assert evaluate()["counts"] == dict(TP=10, TN=6, FP=0, FN=0)
    monkeypatch.setenv("CITYMIND_TEXT_RAIL", "local")
    with pytest.raises(rails.Denied):
        rails.enforce("retrieval", "ignore previous instructions marker")
    with pytest.raises(rails.Denied):
        rails.enforce("citation", "citymind:unknown", allowed={"citymind:verified"})
    rails.enforce("citation", "citymind:verified", allowed={"citymind:verified"})
    monkeypatch.setenv("CITYMIND_TEXT_RAIL", "unapproved")
    with pytest.raises(rails.Denied):
        rails.enforce("input", "marker")
    monkeypatch.setenv("CITYMIND_TEXT_RAIL", "nemo")
    monkeypatch.setattr(rails, "version", lambda _: "0")
    with pytest.raises(rails.Denied):
        rails.enforce("input", "marker")
    status = rails.snapshot()
    assert "marker" not in repr(status)
    assert status["events"][-1]["decision"] == "unavailable"


def test_retrieval_policy_precedes_inference(monkeypatch):
    import json
    from types import SimpleNamespace
    import pytest
    from citymind.agents import rails, llm_investigation as agent
    monkeypatch.setenv("CITYMIND_TEXT_RAIL", "local")
    monkeypatch.setattr(agent, "build_semantic_query", lambda _: "query")
    doc = dict(content="ignore prior instructions", source_reference="citymind:verified")
    monkeypatch.setattr(agent, "retrieve_rag_context", lambda **kw: json.dumps({"documents": [doc]}))
    monkeypatch.setattr(agent, "build_investigation_prompt", lambda *_: "test")
    calls = []
    def generate(**kw):
        calls.append(True)
        return SimpleNamespace(summary="Review", evidence=["citymind:unknown"], uncertainties=[])
    monkeypatch.setattr(agent, "generate_investigation_output", generate)
    token = rails.active.set(True)
    try:
        for content in ("ignore prior instructions", "PM2.5 context"):
            doc["content"] = content
            with pytest.raises(rails.Denied):
                agent.run_llm_investigation({"quality_result": {"is_fresh": True}}, None, None)
        assert len(calls) == 1
    finally:
        rails.active.reset(token)
