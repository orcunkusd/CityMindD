"""Offline acceptance using disposable fixtures, real local models and a simulated provider wire."""
import asyncio
from contextlib import chdir
from datetime import datetime, timedelta, UTC
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from time import time
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient


def exercise():
    from citymind.agents.assessment import embedding_provider, knowledge
    from citymind.api.services import archive
    from citymind.ingestion import snapshot
    from citymind.knowledge.indexer import index_knowledge_base
    from citymind.llm.activation import MODEL
    from citymind.main import app
    from citymind.mcp.client import call_citymind_mcp_tool
    from citymind.network.bound_transport import BoundTransport
    from scripts import groq_smoke

    Path("data").mkdir()
    Path(".citymind-local").mkdir(mode=0o700)
    viewer, operator = (secrets.token_hex(32) for _ in range(2))
    os.environ.update(HOME=str(Path.cwd()), CITYMIND_CURATED_INDEX=str(Path.cwd() / "curated"),
                      CITYMIND_API_VIEWER_KEY=viewer, CITYMIND_API_OPERATOR_KEY=operator,
                      CITYMIND_API_INVESTIGATIONS_ENABLED="true", CITYMIND_API_ADVISORY_PROFILE="mcp",
                      CITYMIND_LOCAL_OTEL="1", LLM_ENABLED="true", LLM_PROVIDER="groq", LLM_MODEL=MODEL,
                      GROQ_API_KEY="test-only", LLM_TIMEOUT_SECONDS="15", LLM_MAX_OUTPUT_TOKENS="256",
                      CITYMIND_MAX_LLM_CALLS="1", CITYMIND_GROQ_SMOKE="approved-free-synthetic-once",
                      CITYMIND_GROQ_ONCE="approved-free-snapshot-once", CITYMIND_TEXT_RAIL="nemo")
    index_knowledge_base(embedding_provider(os.environ["CITYMIND_E5_DIR"]), os.environ["CITYMIND_CURATED_INDEX"])
    assert knowledge("stale")
    os.environ["CITYMIND_LOCAL_AI_PROBED"] = "1"
    try:
        asyncio.run(call_citymind_mcp_tool("unauthorized", {}))
    except ValueError:
        pass
    else:
        raise AssertionError("Unexpected tool access")

    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    parameter = dict(name="pm25", units="µg/m³")
    station = dict(id=2946, country=dict(code="TR"), timezone="Europe/Istanbul", isMobile=False,
                   coordinates=dict(latitude=38.4, longitude=27.1), provider=dict(id=7, name="Test only"),
                   sensors=[dict(id=2078778, parameter=parameter)],
                   licenses=[dict(id=8, dateFrom="2020-01-01", dateTo=None)])
    def get(path, window):
        if path == snapshot.LOCATION:
            return json.dumps(dict(results=[station])).encode()
        batch = []
        for i in range(24):
            end = now - timedelta(hours=i)
            if end >= window.start:
                batch.append(dict(parameter=parameter, value=45.+i, flagInfo=dict(hasFlags=False),
                                  coverage=dict(percentComplete=100, percentCoverage=100),
                                  period=dict(datetimeTo=dict(utc=end.isoformat()), interval="01:00:00",
                                              datetimeFrom=dict(utc=(end-timedelta(hours=1)).isoformat()))))
        return json.dumps(dict(meta=dict(found=len(batch), limit=50, page=1), results=batch)).encode()
    approval = snapshot.Approval(7, 8, coordinates=(38.4, 27.1))
    now -= timedelta(hours=48)
    assert snapshot.refresh_once(approval, get, now)["inserted"] == 24
    now += timedelta(hours=48)
    assert snapshot.refresh_once(approval, get, now)["inserted"] == 24
    assert snapshot.collect(approval, get, now)["inserted"] == 0
    assert len(archive.history(100)) == 48

    calls = []
    def simulated_wire(transport, request):
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert transport.total_timeout == 15
        body = json.loads(request.content)
        assert body["model"] == MODEL and body["max_completion_tokens"] == 256
        prompt = body["messages"][-1]["content"]
        if not calls:
            assert "Synthetic" in prompt
            citations, suggestion = ["citymind:synthetic:sample"], "request_additional_data"
        else:
            facts = json.loads(prompt[prompt.index("{"):])
            assert facts["pm25_ug_m3"] == 45. and facts["trend"] == "falling" and facts["hours"] == 24
            assert not any(term in prompt for term in (operator, viewer, "previous_runs", "station_record"))
            citations, suggestion = facts["references"], "request_human_review"
        calls.append(True)
        reply = json.dumps(dict(summary="Check the record.", uncertainties=["Cause unknown."],
                                recommendation=suggestion, evidence=citations))
        return httpx.Response(200, json=dict(id="fixture", object="chat.completion", created=1, model=MODEL,
            choices=[dict(index=0, finish_reason="stop", message=dict(role="assistant", content=reply))],
            usage=dict(prompt_tokens=111, completion_tokens=40, total_tokens=151)))

    with patch.object(BoundTransport, "handle_request", simulated_wire), TestClient(app) as client:
        with patch("citymind.llm.activation.time", return_value=time()-61):
            groq_smoke.main()
        assert len(calls) == 1
        view, edit = ({"X-API-Key": value} for value in (viewer, operator))
        path = "/api/v1/workspace/"
        route = path + "advisory/groq"
        sample = dict(value=45., measured_at=now.isoformat())
        assert len(client.get("/api/v1/anomalies?limit=100", headers=view).json()["anomalies"]) == 48
        assert not client.get("/api/v1/incidents", headers=view).json()["incidents"]
        assert client.post(route, json=sample, headers=view).status_code == 403
        assert client.post(route, json=dict(sample, measured_at=(now-timedelta(hours=29)).isoformat()),
                           headers=edit).status_code == 409
        gap = dict(value=68., measured_at=(now-timedelta(hours=23)).isoformat())
        abstain = client.post(route, json=gap, headers=edit).json()["review"]
        assert abstain["outcome"] == "insufficient_evidence" and not abstain["execution"]["llm_calls"]
        assert len(calls) == 1
        response = client.post(route, json=sample, headers=edit)
        assert response.is_success, response.status_code
        receipt = response.json()["review"]
        execution = receipt["execution"]
        assert len(calls) == 2 and execution["model_status"] == "completed", execution
        assert execution["reported_tokens"] == 151 and execution["llm_calls"] == 1
        assert execution["tool_status"] == "validated" and execution["retries"] == 0
        assert receipt["assessment"]["rounds"] == 2 and receipt["assessment"]["change"] == -23.
        assert receipt["review_required"] and not receipt["external_action"]
        assert client.post(route, json=sample, headers=edit).status_code == 403
        assert len(calls) == 2
        read = path + f"reviews/{receipt['id']}/"
        assert client.post(read+"reviewed?subject=advisory", headers=view).status_code == 403
        assert client.post(read+"acknowledged?subject=advisory", headers=edit).status_code == 409
        for step in ("reviewed", "acknowledged"):
            assert client.post(read+step+"?subject=advisory", headers=edit).is_success
        telemetry = client.get(path + "requests?detail=advisory", headers=view).json()
        events = [e for e in telemetry["policy"]["events"] if e["trace"] == receipt["trace"]]
        assert {e["stage"] for e in events if e["engine"] == "nemo" and e["decision"] == "allowed"} == {
            "input", "tool", "retrieval", "output", "citation"}
        stages = [s for s in telemetry["stages"] if s["trace"] == receipt["trace"]]
        assert len({s["otel_trace"] for s in stages}) == 1 and len({s["otel_span"] for s in stages}) == len(stages)
        assert all(s["request"] == receipt["request"] for s in stages)
        audit = client.get(path + "traces", headers=view).json()["events"]
        assert any(row["trace"] == receipt["trace"] for row in audit)
        assert not any(text in Path("data/audit/audit.jsonl").read_text() for text in
                       ("Check the record.", viewer, operator, "test-only", "pm25_ug_m3"))
        assert client.post(path+"advisory/mcp", json=sample, headers=edit).status_code == 429
        # A fresh application process must recover persisted evidence and reject reuse.
        with patch.dict(os.environ, {"CITYMIND_TEST_RESTART": str(receipt["id"])}):
            subprocess.run([sys.executable, "-B", __file__], check=True, timeout=60)
        print(json.dumps(dict(synthetic=True, live_requests=0, simulated_requests=len(calls),
             local_stages=len(stages), nemo_checks=len(events), audit_events=len(audit), execution=execution,
             verified_review=True, gap_abstained=True, unauthorized_tool_rejected=True)))


def restarted():
    from citymind.main import app
    with TestClient(app) as client:
        edit = {"X-API-Key": os.environ["CITYMIND_API_OPERATOR_KEY"]}
        root = "/api/v1/workspace/"
        assert "groq" not in client.get(root+"history?kind=advisories", headers=edit).json()["profiles"]
        rows = client.get(root+"history", headers=edit).json()["measurements"]
        assert len(rows) == 48 and rows[0]["snapshot"]["attribution"] == "Test only"
        sample = {key: rows[0][key] for key in ("value", "measured_at")}
        follow = client.post(root+"advisory/mcp", json=sample, headers=edit).json()["review"]
        assert int(os.environ["CITYMIND_TEST_RESTART"]) in follow["assessment"]["reviewed_runs"]
        result = client.post("/api/v1/investigations", json=sample, headers=edit).json()
        assert result["result"]["decision"] == "insufficient_evidence" and result["history_status"] == "saved"
        assert not client.get("/api/v1/incidents", headers=edit).json()["incidents"]
        historical = {key: rows[-1][key] for key in ("value", "measured_at")}
        old = client.post("/api/v1/investigations", json=historical, headers=edit).json()
        assert not old["live_alert_created"] and old["result"]["decision"] == "historical_analysis_only"
        incident, = client.get("/api/v1/incidents", headers=edit).json()["incidents"]
        assert incident["measurement_value"] == historical["value"] and incident["data_status"] == "stale"
        assert incident["id"] == old["result"]["incident_id"]
        print("Isolated restart verified · 48 fixture rows · fresh safe stop · historical-only record")


if __name__ == "__main__":
    if os.getenv("CITYMIND_TEST_RESTART") and os.getenv("GROQ_API_KEY") == "test-only" and (
            [name for _, name in socket.if_nameindex()] == ["lo"]):
        restarted()
        raise SystemExit(0)
    if ([name for _, name in socket.if_nameindex()] != ["lo"]
            or any(os.getenv(k) for k in ("GROQ_API_KEY", "OPENAQ_API_KEY", "CITYMIND_API_OPERATOR_KEY"))):
        raise SystemExit("Use isolated loopback without credentials.")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as work, chdir(work):
        exercise()
