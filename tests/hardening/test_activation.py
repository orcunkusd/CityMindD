"""Private activation controls. Never contact an external service or populate operational data."""
from datetime import datetime, timedelta, UTC
import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".citymind-local").mkdir(mode=0o700)
    for k, v in dict(OPENAQ_API_KEY="fixture", CITYMIND_OPENAQ_PROFILE="approved-free-izmir-hourly",
                     CITYMIND_OPENAQ_PROVIDER="7", CITYMIND_OPENAQ_LICENSE="8",
                     CITYMIND_OPENAQ_LATITUDE="38.4", CITYMIND_OPENAQ_LONGITUDE="27.1",
                     CITYMIND_GROQ_SMOKE="approved-free-synthetic-once", GROQ_API_KEY="fixture",
                     CITYMIND_TEXT_RAIL="nemo", LLM_ENABLED="true", LLM_PROVIDER="groq",
                     LLM_MODEL="openai/gpt-oss-120b", LLM_TIMEOUT_SECONDS="15",
                     LLM_MAX_OUTPUT_TOKENS="256").items():
        monkeypatch.setenv(k, v)
    return tmp_path


def test_initial_only_and_pinned_refresh(isolated, monkeypatch):
    from citymind.ingestion import snapshot
    from citymind.api.routers.workspace import archive_history
    from citymind.network.bound_transport import BoundTransport
    times = [datetime(2026, 12, 12, 11, 42, tzinfo=UTC)]
    class Clock:
        @staticmethod
        def now(tz):
            return times[0]
    calls = []
    parameter = dict(name="pm25", units="µg/m³")
    station = dict(id=2946, country=dict(code="TR"), timezone="Europe/Istanbul", isMobile=False,
                   coordinates=dict(latitude=38.4, longitude=27.1), provider=dict(id=7, name="Test only"),
                   sensors=[dict(id=2078778, parameter=parameter)],
                   licenses=[dict(id=8, dateFrom="2020-01-01", dateTo=None)])
    def reply(transport, request):
        assert request.url.host == "api.openaq.org" and transport.total_timeout == 12
        calls.append(request.url.path)
        if request.url.path == snapshot.LOCATION:
            return httpx.Response(200, json=dict(results=[station]))
        assert request.url.path == snapshot.READINGS
        params = request.url.params
        end = datetime.fromisoformat(params["datetime_to"])
        begin = datetime.fromisoformat(params["datetime_from"])
        assert end.minute == 0 and end - begin == timedelta(hours=24 if len(calls) == 2 else 3)
        rows = []
        while end >= begin:
            rows.append(dict(value=10., parameter=parameter, flagInfo=dict(hasFlags=False),
                             period=dict(datetimeTo=dict(utc=end.isoformat()), interval="01:00:00",
                                         datetimeFrom=dict(utc=(end-timedelta(hours=1)).isoformat())),
                             coverage=dict(percentComplete=100, percentCoverage=100)))
            end -= timedelta(hours=1)
        return httpx.Response(200, json=dict(meta=dict(page=1, limit=50, found=len(rows)), results=rows))
    monkeypatch.setattr(BoundTransport, "handle_request", reply)
    monkeypatch.setattr(snapshot, "datetime", Clock)
    monkeypatch.setenv("CITYMIND_OPENAQ_CYCLES", "2")
    with pytest.raises(PermissionError):
        snapshot.run()
    monkeypatch.setenv("CITYMIND_OPENAQ_CYCLES", "1")
    monkeypatch.setenv("CITYMIND_OPENAQ_HOURS", "48")
    with pytest.raises(PermissionError):
        snapshot.run()
    monkeypatch.setenv("CITYMIND_OPENAQ_HOURS", "24")
    monkeypatch.setenv("CITYMIND_OPENAQ_PROFILE", "approved-free-izmir-refresh")
    with pytest.raises(PermissionError):
        snapshot.run()
    assert not calls
    monkeypatch.setenv("CITYMIND_OPENAQ_PROFILE", "approved-free-izmir-hourly")
    snapshot.run()
    assert snapshot.status()["inserted"] == 24
    assert len(archive_history()["measurements"]) == 24
    times[0] += timedelta(hours=1)
    with pytest.raises(PermissionError):
        snapshot.run()
    monkeypatch.setenv("CITYMIND_OPENAQ_PROFILE", "approved-free-izmir-refresh")
    monkeypatch.setenv("CITYMIND_OPENAQ_LATITUDE", "38.41")
    with pytest.raises(PermissionError):
        snapshot.run()
    monkeypatch.setenv("CITYMIND_OPENAQ_LATITUDE", "38.4")
    snapshot.run()
    assert snapshot.status()["inserted"] == 1
    assert calls == [snapshot.LOCATION, snapshot.READINGS]*2
    rows = archive_history()["measurements"]
    assert len(rows) == 25 and rows[0]["snapshot"]["license"] == 8
    assert rows[-1]["snapshot"]["attribution"] == "Test only"
    assert rows[0]["snapshot"]["acquired"] != rows[-1]["snapshot"]["acquired"]


def test_snapshot_rate_limit_stops_worker(isolated, monkeypatch):
    from citymind.ingestion import snapshot
    from citymind.network.errors import NetworkRequestFailed
    with patch.object(snapshot.SecureHTTPClient, "_request_once", return_value=httpx.Response(429)) as request:
        with pytest.raises(NetworkRequestFailed):
            snapshot.run()
        assert request.call_count == 1
        assert snapshot.worker_status()["outcome"] == "stopped_on_error"
        monkeypatch.setenv("CITYMIND_OPENAQ_PROFILE", "approved-free-izmir-refresh")
        with pytest.raises(PermissionError):
            snapshot.run()
        assert request.call_count == 1 and not snapshot.status()


def test_refuse_contradictory_coverage(isolated):
    from citymind.ingestion.snapshot import _reading
    end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=1)
    row = dict(value=4., parameter=dict(name="pm25", units="µg/m³"),
               period=dict(datetimeFrom=dict(utc=start.isoformat()), datetimeTo=dict(utc=end.isoformat()),
                           interval="01:00:00"))
    for data in (None, {}, dict(percentComplete=100, percentCoverage=50),
                 dict(percentComplete=100, expectedCount=2, observedCount=1)):
        with pytest.raises(ValueError):
            _reading(dict(row, coverage=data), start, end)


def test_wrong_smoke_scope_never_opens_client(isolated, monkeypatch):
    from citymind.llm.errors import LLMConfigurationError
    from scripts import groq_smoke
    for name, value in [("LLM_MAX_OUTPUT_TOKENS", "257"), ("LLM_TIMEOUT_SECONDS", "15.1"),
                        ("LLM_MODEL", "not-approved"), ("CITYMIND_OFFLINE_DEMO", "1"),
                        ("CITYMIND_TEXT_RAIL", "local")]:
        with monkeypatch.context() as context:
            context.setenv(name, value)
            with pytest.raises(LLMConfigurationError):
                groq_smoke.main()
    assert not list(Path(".citymind-local").iterdir())


def test_smoke_receipt_binding_expiry_and_replay(isolated, monkeypatch):
    from citymind.llm import activation as a
    from citymind.agents.grounded import available
    config = a.bounded_config()
    for key, value in dict(CITYMIND_GROQ_ONCE="approved-free-snapshot-once", CITYMIND_LOCAL_AI_PROBED="1",
                           CITYMIND_API_ADVISORY_PROFILE="mcp").items():
        monkeypatch.setenv(key, value)
    assert not available()
    with a.reserve(smoke=True) as stream, patch.object(a, "time", return_value=100):
        a.confirm_smoke(stream, config)
    with pytest.raises(FileExistsError):
        a.reserve(smoke=True)
    for stamp in (99, 159, 3700):
        with patch.object(a, "time", return_value=stamp):
            assert not available()
    with patch.object(a, "time", return_value=160):
        assert available()
        with monkeypatch.context() as context:
            context.setenv("GROQ_API_KEY", "rotated")
            assert not available()
        with a.reserve(smoke=False):
            pass
        assert not available()
        with pytest.raises(FileExistsError):
            a.reserve(smoke=False)


def test_failed_smoke_is_spent_and_citation_must_match(isolated, monkeypatch):
    from scripts import groq_smoke
    from citymind.agents import rails
    from citymind.network.bound_transport import BoundTransport
    async def detector(stage, text):
        pass
    monkeypatch.setattr(rails, "nemo", detector)
    reply = json.dumps(dict(summary="Check coverage", uncertainties=["Unknown source"],
                            evidence=["citymind:unauthorized"], recommendation="request_additional_data"))
    response = httpx.Response(200, json=dict(id="test", object="chat.completion", created=1,
        model="openai/gpt-oss-120b", choices=[dict(index=0, finish_reason="stop",
        message=dict(role="assistant", content=reply))],
        usage=dict(prompt_tokens=5, completion_tokens=7, total_tokens=12)))
    with patch.object(BoundTransport, "handle_request", return_value=response) as request:
        with pytest.raises(rails.Denied):
            groq_smoke.main()
        with pytest.raises(FileExistsError):
            groq_smoke.main()
        assert request.call_count == 1
    assert not Path(".citymind-local/groq-smoke-v1").read_bytes()


def test_model_requires_usage_and_exact_identity(isolated):
    from citymind.llm.activation import bounded_config
    from citymind.llm.usage_context import strict_receipt
    from citymind.llm.errors import LLMResponseError
    from citymind.llm.groq_provider import GroqProvider
    from citymind.network.bound_transport import BoundTransport
    good = dict(prompt_tokens=1, completion_tokens=2, total_tokens=3)
    bad = dict(prompt_tokens=1, completion_tokens=257, total_tokens=258)
    config = bounded_config()
    token = strict_receipt.set(True)
    try:
        for model, usage in (("substitute", good), (config.model, None), (config.model, bad)):
            response = httpx.Response(200, json=dict(id="test", object="chat.completion", created=1, model=model,
                choices=[dict(index=0, finish_reason="stop", message=dict(role="assistant", content="ok"))],
                usage=usage))
            with patch.object(BoundTransport, "handle_request", return_value=response), GroqProvider(config) as p:
                with pytest.raises(LLMResponseError):
                    p.generate("Synthetic")
    finally:
        strict_receipt.reset(token)


def test_actual_local_span_correlation(isolated, monkeypatch):
    from uuid import uuid4
    from citymind.observability.advisory import stage, summary, workflow_trace
    from citymind.observability.request import active_request_id
    monkeypatch.setenv("CITYMIND_LOCAL_OTEL", "1")
    request = str(uuid4())
    token = active_request_id.set(request)
    try:
        with workflow_trace():
            with stage("time window"):
                pass
            with pytest.raises(ValueError), stage("verify evidence"):
                raise ValueError("private marker")
        rows = [r for r in summary()["stages"] if r["request"] == request]
        assert len(rows) == 2 and rows[0]["otel_trace"] == rows[1]["otel_trace"]
        assert rows[0]["otel_span"] != rows[1]["otel_span"]
        assert "private marker" not in repr(rows) and rows[1]["status"] == "failed"
    finally:
        active_request_id.reset(token)


def test_provider_session_minimizes_environment(isolated, monkeypatch):
    from scripts.provider_session import session
    monkeypatch.setenv("CITYMIND_API_OPERATOR_KEY", "fixture")
    monkeypatch.setenv("CITYMIND_ALLOW_LIVE_ADVISORY", "true")
    monkeypatch.setenv("CITYMIND_OPENAQ_CYCLES", "4")
    with patch("builtins.input", side_effect=["7", "8", "38.4", "27.1"]):
        data, key, _ = session("initial", 1)
    assert key == "OPENAQ_API_KEY" and data["CITYMIND_OPENAQ_CYCLES"] == "1"
    with pytest.raises(ValueError):
        session("initial", 2)
    smoke, key, _ = session("smoke", 1)
    assert key == "GROQ_API_KEY" and smoke["LLM_MAX_OUTPUT_TOKENS"] == "256"
    assert smoke["CITYMIND_MAX_RUNTIME_SECONDS"] == smoke["LLM_TIMEOUT_SECONDS"] == "15"
    advisory, _, argv = session("advisory", 1)
    assert "--groq-once" in argv and "LLM_ENABLED" not in advisory
    for env in (data, smoke, advisory):
        assert env["ORT_DISABLE_TELEMETRY"] == "1"
        assert not {"OPENAQ_API_KEY", "GROQ_API_KEY", "CITYMIND_API_OPERATOR_KEY",
                    "CITYMIND_ALLOW_LIVE_ADVISORY"}.intersection(env)
